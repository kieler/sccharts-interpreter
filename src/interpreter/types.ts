import {
  Action,
  SCChartModel,
  State,
  Transition,
  ReferenceParameter,
} from "../schema/types.js";

export enum Severity {
  Error,
  Warning,
}

export interface Message {
  severity: Severity;
  text: string;
}

export interface TransitionEdge {
  from: StateNode;
  to?: StateNode;
  transition: Transition;
}

export interface StateNode {
  id: string;

  weakEdges: TransitionEdge[];
  strongEdges: TransitionEdge[];
  joinEdges: TransitionEdge[];

  entryActions: Action[];
  duringActions: Action[];
  exitActions: Action[];

  subgraphs?: StateGraph[];
  graph: StateGraph;
  state: State;

  referencedContext?: Context;
  referencedVarMap?: Map<string, ReferenceParameter[]>;
}

export interface StateGraph {
  id: string;
  parent: StateNode | undefined;
  edges: TransitionEdge[];
  nodes: StateNode[];
  initialNode?: StateNode;
  terminated: boolean;
  activeNode: StateNode | undefined;
}

export interface Variable {
  id: string;
  scope: string; // Mainly for local varibales
  type: string;
  value: any;
  preValue: any;
}

export interface Context {
  label: string;
  model: SCChartModel;
  graph: StateGraph;

  // name -> var / vars if multiple have the same name but different scope
  variables: Map<string, Variable | Variable[]>;
  outputVariables: string[];
  inputVariables: string[];

  nodeMap: Map<string, StateNode>;
  errorMode: "strict" | "warnings-only";
  messages: Message[];
  activeNodes: Set<StateNode>;

  functionCache: Map<string, Function>;

  // The models in the loaded file, used for local reference charts
  localModels?: SCChartModel;
}

export interface TickResult {
  terminated: boolean;
  variables: Record<string, unknown>;
  messages: Message[];
  telemetry: Record<string, unknown>;
}
