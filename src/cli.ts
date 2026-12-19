import { readFileSync } from "node:fs";
import readline from "node:readline";
import { tick } from "./interpreter/run.js";
import { SCChartModel } from "./schema/types.js";
import { setupContext } from "./interpreter/utils.js";
import { Context, TickResult } from "./interpreter/types.js";

import { EmptyFileSystem } from "langium";
import { parseHelper } from "langium/test";
import { createSCChartsServices } from "./grammar/sccharts-module.js";

import { preProcess, convertSCTXtoSchema } from "./converter/functions.js";

import { SCTX } from "./grammar/generated/ast.js";

const filePath = process.argv[2];
const wonly = process.argv.includes("-Wonly");
const IOonly = process.argv.includes("-IOonly");
const Ionly = process.argv.includes("-Ionly");
const Oonly = process.argv.includes("-Oonly");

const jsonInputs = process.argv.includes("-i")
  ? process.argv[process.argv.indexOf("-i") + 1]
  : undefined;

if (wonly) {
  console.log("Warning-only mode enabled");
}

function usage_error() {
  console.error(
    "Usage: npm run cli -- <path-to-model.json> [-Wonly] [-IOonly] [-i inputs-list]",
  );
}

function final_message(result: TickResult) {
  console.log("Model terminated - Final Variables:", result.variables);
  process.exit(0);
}

async function convertSctxToJson(model: string): Promise<SCChartModel> {
  model = preProcess(model);

  const services = createSCChartsServices(EmptyFileSystem);
  const parse = parseHelper<SCTX>(services.SCCharts);
  const document = await parse(model as string, { validation: true });

  if (
    document.parseResult.lexerErrors.length > 0 ||
    document.parseResult.parserErrors.length > 0
  ) {
    console.error(model);
    console.error(
      "Errors:",
      document.parseResult.lexerErrors,
      document.parseResult.parserErrors,
    );
    throw new Error("Lexer or Parser errors occurred");
  }

  return convertSCTXtoSchema(document.parseResult.value, filePath);
}

if (!filePath) {
  usage_error();
  process.exit(1);
}

const loadStart = performance.now();

let model: unknown;
try {
  model = readFileSync(filePath, "utf-8");
} catch (err) {
  const e = err as Error;
  console.error(`Failed to read file: ${e.message}`);
  process.exit(1);
}

const parseStart = performance.now();
if (filePath.endsWith(".sctx")) {
  model = await convertSctxToJson(model as string);
} else if (filePath.endsWith(".json")) {
  model = JSON.parse(model as string);
} else {
  console.error("Unsupported file type. Only .sctx and .json are supported.");
  process.exit(1);
}
const parsetime = performance.now() - parseStart;

type Item = Record<string, boolean>;

let globalContext: Context;
let referenceMapping: Record<string, SCChartModel> = {};
let attempts = 0;

// Automatically and recursively convert referenced files
const buildStart = performance.now();
while (true) {
  try {
    globalContext = setupContext(
      model as SCChartModel,
      wonly,
      filePath,
      referenceMapping,
    );
    break;
  } catch (err) {
    const e = err as Error;
    if (!e.message.startsWith("Reference missing") || ++attempts > 100) throw e;
    const [_error, path] = e.message.split(":").map((s) => s.trim());
    console.error(path, filePath);

    let newPath = path;
    const sameFile = newPath === filePath;
    if (!sameFile) newPath = newPath.replace(".json", ".sctx");

    let raw: string;

    try {
      raw = readFileSync(newPath, "utf-8");
    } catch (err) {
      console.error(
        `Failed to read file ${newPath}: ${(err as Error).message}`,
      );
      process.exit(1);
    }

    if (!sameFile) {
      referenceMapping[path] = (await convertSctxToJson(raw)) as SCChartModel;
    } else {
      referenceMapping[path] = JSON.parse(raw) as SCChartModel;
    }
  }
}

const buildtime = performance.now() - buildStart;

console.log("Setup successful. Model", globalContext.model[0].label, "loaded.");

var returnVars: Record<string, any> = {};
for (const varName of globalContext.variables.keys()) {
  const value = globalContext.variables.get(varName);
  if (Array.isArray(value)) {
    for (const v of value) {
      returnVars[v.scope + "_" + varName] = v.value;
    }
  } else {
    returnVars[varName] = value!.value;
  }
}
const totaltime = performance.now() - loadStart;
const loadTelemetry = { parsetime, buildtime, totaltime };
console.log(
  JSON.stringify({ variables: returnVars, telemetry: loadTelemetry }, null, 2),
);

if (jsonInputs == undefined) {
  // Interactive mode: read inputs one tick at the time
  const rl = readline.createInterface({
    input: process.stdin,
    output: process.stdout,
  });

  const prompt = () => {
    rl.question("Input (JSON): ", async (answer) => {
      let input: Item;

      if (answer.trim() == "") {
        answer = "{}";
      }

      if (answer.trim() == "exit") {
        rl.close();
        process.exit(0);
      }

      try {
        input = JSON.parse(answer);
      } catch (err) {
        const e = err as Error;
        console.error(`Failed to parse input: ${e.message}`);
        prompt();
        return;
      }

      const result = tick(globalContext, input);
      var outputVars: Record<string, any> = {};
      if (Oonly || IOonly) {
        // Output variables only
        for (const varName of globalContext.outputVariables) {
          outputVars[varName] = result.variables[varName];
        }
      } else if (Ionly || IOonly) {
        // Input variables only
        for (const varName of globalContext.inputVariables) {
          outputVars[varName] = result.variables[varName];
        }
      } else {
        outputVars = result.variables;
      }

      result.variables = outputVars;

      console.log(JSON.stringify(result, null, 2));

      if (result.terminated) {
        rl.close();
        final_message(result);
      }
      prompt();
    });
  };

  prompt();
} else {
  if (!jsonInputs) {
    usage_error();
    process.exit(1);
  }

  let inputs: Item[];
  try {
    inputs = JSON.parse(jsonInputs);
  } catch (err) {
    const e = err as Error;
    console.error(`Failed to read/parse input list: ${e.message}`);
    process.exit(1);
  }

  for (const input of inputs) {
    const result = tick(globalContext, input);
    var outputVars: Record<string, any> = {};
    if (Oonly || IOonly) {
      // Output variables only
      for (const varName of globalContext.outputVariables) {
        outputVars[varName] = result.variables[varName];
      }
    } else if (Ionly || IOonly) {
      // Input variables only
      for (const varName of globalContext.inputVariables) {
        outputVars[varName] = result.variables[varName];
      }
    } else {
      outputVars = result.variables;
    }
    result.variables = outputVars;

    console.log(JSON.stringify(result, null, 2));

    if (result.terminated) {
      console.log("Model terminated - Final Variables:", result.variables);
      process.exit(0);
    }
  }
}
