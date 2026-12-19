import { Severity, TickResult } from "./types.js";
import { clearMessages, raise } from "./errors.js";
import { parseEffect, parseExpression, parseTrigger } from "./parser.js";
import { Context, StateGraph, StateNode, TransitionEdge } from "./types.js";
import { Action } from "../schema/types.js";
import { assignInputVariables, getNumberOfActiveStates } from "./utils.js";
import {
  getVariable,
  setPreVariables,
  setVariable,
  setVariableByIndex,
} from "./variables.js";

// Navigate through array elements to get a specific indexed value.
function getIndexedValue(
  value: any,
  indices: (number | string)[],
  context: Context,
  node: StateNode,
): any {
  if (indices.length === 0) return value;
  let current = value;
  for (const idx of indices) {
    if (!Array.isArray(current)) return undefined;
    const resolvedIndex =
      typeof idx === "string" ? parseExpression(idx, context, node) : idx;
    current = current[resolvedIndex];
  }
  return current;
}

function addRegionsToRuntime(
  graphs: StateGraph[] | undefined,
  context: Context,
) {
  if (!graphs) return;

  for (const graph of graphs) {
    if (graph.terminated) return;
    if (!graph.initialNode) return;

    if (!graph.activeNode) graph.activeNode = graph.initialNode;
    processNode(graph.activeNode, context, true);
  }
}

function resetNode(node: StateNode, context: Context) {
  node.subgraphs?.forEach((graph) => {
    graph.activeNode = undefined;
    graph.terminated = false;

    for (const subNode of graph.nodes) {
      resetNode(subNode, context);
    }
  });
}

function walkEdge(
  edge: TransitionEdge,
  context: Context,
  immediateOnly: boolean,
): boolean {
  // Returns true if edge was walked.
  if (
    immediateOnly &&
    !(
      edge.transition.isImmediate || edge.transition.preemption == "termination"
    )
  )
    return false;

  const guardPass =
    !edge.transition.guard ||
    parseTrigger(edge.transition.guard, context, edge.from);

  if (!guardPass) return false;
  if (!edge.to) return false;

  if (edge.transition.preemption == "termination") {
    // Join edges can come from states and regions or from reference charts

    if (edge.from.subgraphs != undefined) {
      // This is a regular subgraph from a states inner logic or region
      const subGraphsDone = edge.from.subgraphs
        ?.flatMap((graph) => graph.terminated)
        .every((x) => x);
      if (!subGraphsDone) return false;
    } else {
      // This is with Reference Charts
      if (!edge.from.referencedContext?.graph.terminated) return false;
    }
  }

  // Clear the history of the state upon entry and all subgraphs
  if (!edge.transition.history) resetNode(edge.to, context);

  doActions(edge.from.exitActions, context, edge.from);

  if (edge.transition.action)
    parseEffect(edge.transition.action, context, edge.from);

  if (!edge.to.state.isFinal) edge.to.graph.terminated = false;
  edge.to.graph.activeNode = edge.to;
  context.activeNodes.delete(edge.from);

  if (edge.to.state.isFinal) {
    edge.to.graph.terminated = true;
  } else {
    context.activeNodes.add(edge.to);
  }

  processNode(edge.to, context, true);

  // Implicitly consider all edges from a connector to be immediate
  if (edge.to.state.isConnector) processNode(edge.to, context);

  return true;
}

function doActions(actions: Action[], context: Context, node: StateNode) {
  for (const action of actions) {
    if (!action.guard || parseTrigger(action.guard, context, node)) {
      parseEffect(action.action, context, node);
    }
  }
}

function processNode(
  node: StateNode,
  context: Context,
  entering: boolean = false,
): void {
  // If entering only do immediate outgoing transitions and entering actions

  if (node.state.isFinal) node.graph.terminated = true;
  context.activeNodes.add(node);

  if (entering) {
    doActions(node.entryActions, context, node);
  }

  for (const edge of node.strongEdges) {
    // If the guard passes for a strong abort, the inner behaviour is not executed
    if (walkEdge(edge, context, entering)) return;
  }

  if (!entering) {
    doActions(node.duringActions, context, node);
  }

  if (entering) {
    addRegionsToRuntime(node.subgraphs, context);
  }

  if (node.subgraphs && !entering) {
    for (const subgraph of node.subgraphs) {
      if (subgraph.activeNode) {
        processNode(subgraph.activeNode, context);
      } else if (subgraph.initialNode) {
        // If no activeNode exists, the graph has not been initialised
        processNode(subgraph.initialNode, context);
      }
    }

    const subGraphsDone = node.subgraphs
      ?.flatMap((graph) => graph.terminated)
      .every((x) => x);
    if (subGraphsDone) {
      doActions(node.exitActions, context, node);
    }
  }

  if (node.referencedContext && node.referencedVarMap) {
    // INPUT PASS: outer → inner
    for (const [outer, mappings] of node.referencedVarMap.entries()) {
      for (const mapping of mappings) {
        if (!node.referencedContext.inputVariables.includes(mapping.from!))
          continue;

        let outerVal = getVariable(outer, node, context);
        if (outerVal === undefined) {
          outerVal = parseExpression(outer, context, node);
        }

        // If indices exist, extract the specific element from the outer array;
        // otherwise use the whole value.
        const innerVal =
          mapping.indices.length > 0
            ? getIndexedValue(outerVal, mapping.indices, context, node)
            : outerVal;

        setVariable(mapping.from!, innerVal, node, node.referencedContext);
      }
    }

    // If the result of this tick is ever needed
    // this is normal tick(), so it still returns it
    tick(node.referencedContext, {}, false);

    // OUTPUT PASS: inner → outer
    for (const [outer, mappings] of node.referencedVarMap.entries()) {
      for (const mapping of mappings) {
        const innerVal = getVariable(
          mapping.from!,
          node,
          node.referencedContext,
        );

        // If indices exist, write to the specific element; otherwise replace whole variable.
        if (mapping.indices.length > 0) {
          setVariableByIndex(outer, mapping.indices, innerVal, node, context);
        } else {
          setVariable(outer, innerVal, node, context);
        }
      }
    }
  }

  for (const edge of node.weakEdges) {
    if (walkEdge(edge, context, entering)) return;
  }

  for (const edge of node.joinEdges) {
    if (walkEdge(edge, context, entering)) return;
  }
}

export function tick(
  context: Context,
  inputs: Record<string, unknown>,
  assignInputs: boolean = true,
): TickResult {
  // assignInputs: True by default and only set to false, when the
  //   tick of a reference chart is called, because that has its own
  //   state and the inputs are set manually via the variable mapping

  const startTime = performance.now();

  if (!context.graph.activeNode)
    return {
      terminated: false,
      variables: {},
      messages: [],
      telemetry: {
        ticktime: performance.now() - startTime,
        activeStates: 0,
      },
    };

  setPreVariables(context);

  if (assignInputs) assignInputVariables(context, inputs);
  processNode(context.graph.activeNode, context);

  context.activeNodes.forEach(function (node: StateNode) {
    if (node.state.isConnector) {
      raise(
        context,
        Severity.Error,
        `Ending a tick in a connector is not allowed. Connector: ${node.id}`,
      );
    }
  });

  const messages = context.messages;
  clearMessages();
  context.messages = [];

  const ticktime = performance.now() - startTime;

  var returnVars: Record<string, any> = {};
  for (const varName of context.variables.keys()) {
    const value = context.variables.get(varName);
    if (Array.isArray(value)) {
      for (const v of value) {
        returnVars[v.scope + "_" + varName] = v.value;
      }
    } else {
      returnVars[varName] = value!.value;
    }
  }

  return {
    terminated: context.graph.terminated,
    variables: returnVars,
    messages: messages,
    telemetry: {
      ticktime: ticktime,
      activeStates: getNumberOfActiveStates(context),
    },
  };
}
