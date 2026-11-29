import json
import os
import random
import subprocess
from pathlib import Path

from typing_extensions import Any

from tests.utils import create_custom_log, generate_random_string, get_model_info

BASE_DIR = Path(__file__).parent.parent.resolve()
PROJECT_ROOT = BASE_DIR.parent
CONFIG_FILE = PROJECT_ROOT / "kico_config.json"
PRE_PASS_DIR = BASE_DIR / "prePassCache"


def _langium_mode() -> bool:
    return os.environ.get("NO_LANGIUM") is None


def _reset_exe_mode() -> bool:
    return os.environ.get("FORCE_RESET_EXE") != None


def _reset_json_mode() -> bool:
    return os.environ.get("FORCE_RESET_JSON") != None


def _reset_pre_pass_mode() -> bool:
    return os.environ.get("FORCE_RESET_PREPASS") != None


def _cache_langium_mode() -> bool:
    return os.environ.get("CACHE_LANGIUM_JSON") != None


def _profile_mode() -> bool:
    return os.environ.get("PROFILE") != None


def get_java_jar_path() -> str:
    """Read the configured Java JAR path from kico_config.json."""
    if not CONFIG_FILE.exists():
        return ""
    with open(CONFIG_FILE) as f:
        config: dict[str, str] = json.load(f)
    jar_path = config.get("java_jar_path", "")

    if jar_path and not Path(jar_path).is_absolute():
        jar_path = str(PROJECT_ROOT / jar_path)
    return jar_path


def run_npm(
    model_path: Path,
    inputs: list[dict[str, Any]],
    wonly: bool,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:

    string_inputs = (
        str(inputs).replace("'", '"').replace("False", "false").replace("True", "true")
    )

    result = subprocess.run(
        [
            "npm",
            "run",
            "cli",
            "--",
            str(model_path),
            f"{'-Wonly' if wonly else ''}",
            "-i",
            f"{string_inputs}",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    return result


class TestRunner:
    __test__: bool = False

    def __init__(
        self,
        model_path: Path | str,
        seed: int = 42,
        wonly: bool = False,
        no_log: bool = False,
    ):
        self.jar_path: str = get_java_jar_path()
        if not self.jar_path or self.jar_path == "":
            raise FileNotFoundError("KiCo not found\n")

        self.random: random.Random = random.Random(42)
        if isinstance(model_path, str):
            model_path = Path(model_path).resolve()

        self.model_path: Path = model_path
        self.wonly: bool = wonly
        self.no_log: bool = no_log
        self._model_info: dict | None = None
        # Keep reference to original path (before suffix changes)
        self._original_model_path: Path = model_path

        if not _langium_mode() or _cache_langium_mode():
            self.model_path = self.model_path.with_suffix(".json")

    def kico_compile_sctx_to_json(
        self, sctx_path: Path, output_path: Path | None = None
    ):
        """
        If the output path is not set, it defaults to save the json file
        in the same place as the sctx and with the same name
        """

        if not self.jar_path:
            raise FileNotFoundError("KiCo not found\n")

        result = subprocess.run(
            [
                "java",
                "-jar",
                self.jar_path,
                "-s",
                "de.cau.cs.kieler.sccharts.SCTXToJSON",
                "-o",
                str(sctx_path.with_suffix(".json"))
                if output_path is None
                else output_path,
                str(sctx_path),
            ],
            check=False,
            capture_output=True,
            text=True,
        )

        if result.returncode != 0:
            raise RuntimeError(
                f"Failed to compile {sctx_path} using JAR at {self.jar_path}:\n{result.stderr}"
            )

    def __run_kico_system(self, input: Path, output: Path, system: str):
        if not self.jar_path:
            raise FileNotFoundError("KiCo not found\n")

        result = subprocess.run(
            [
                "java",
                "-jar",
                self.jar_path,
                "-s",
                system,
                "-o",
                str(output),
                str(input),
            ],
            check=False,
            capture_output=True,
            text=True,
        )

        if result.returncode != 0:
            raise RuntimeError(
                f"Failed to run system {system} on {input} using JAR at {self.jar_path}:\n{result.returncode}, {result.stderr}"
            )

    def kico_compile_sctx_to_exe(
        self, sctx_path: Path, output_path: Path | None = None
    ):
        """
        If the output path is not set, it defaults to save the json file
        in the same place as the sctx and with the same name
        """

        output_path = (
            sctx_path.with_suffix(".exe") if output_path is None else output_path
        )
        self.__run_kico_system(
            sctx_path, output_path, "de.cau.cs.kieler.sccharts.simulation.netlist.c"
        )

    def langium_compile_sctx_to_json(
        self, sctx_path: Path, output_path: Path | None = None
    ):
        """
        If the output path is not set, it defaults to save the json file
        in the same place as the sctx and with the same name
        with the prefix 'langium_'
        """

        if output_path is None:
            name = "langium_" + sctx_path.with_suffix(".json").name
            output_path = sctx_path.parent / name

        result = subprocess.run(
            [
                "npm",
                "run",
                "convert-sctx",
                str(sctx_path),
                output_path,
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Failed to compile {sctx_path} using langium converter:\n{result.stderr}"
            )

    def __run_json(self, inputs: list[dict[str, Any]]):
        path = self.model_path
        if _cache_langium_mode():
            name = "langium_" + self.model_path.name
            path = self.model_path.parent / name

        if _reset_json_mode() or not os.path.exists(path):
            if _langium_mode():
                self.langium_compile_sctx_to_json(self.model_path.with_suffix(".sctx"))
            else:
                self.kico_compile_sctx_to_json(self.model_path.with_suffix(".sctx"))

        result = run_npm(path, inputs, self.wonly)

        if result.returncode != 0:
            raise RuntimeError(f"Failed to run model {path}:\n{result.stderr}")

        return result

    def __run_sctx(self, inputs: list[dict[str, Any]]):
        result = run_npm(self.model_path.with_suffix(".sctx"), inputs, self.wonly)

        if result.returncode != 0:
            raise RuntimeError(
                f"Failed to run model {self.model_path}:\n{result.stderr}"
            )

        return result

    def parse_interpreter_output(self, stdout: str) -> list[dict[str, Any]]:
        # The stdout can begin with 'Ambiguous Alternatives Detected ...'
        # from langium, which can include a '{' so this needs to be filtered out
        output_start = stdout.index("Setup successful")
        output_start = stdout[output_start:].index("{") + output_start

        if "Model terminated - Final Variables:" in stdout:
            stdout = stdout[: stdout.index("Model terminated - Final Variables:")]

        # Remove lines starting with [...] key words
        filter_words = ["[WARNING]", "[MODEL PRINT]"]
        for word in filter_words:
            if word in stdout:
                stdout = "\n".join(
                    [line for line in stdout.splitlines() if not line.startswith(word)]
                )

        stdout = stdout[output_start:].replace("}\n{", "},{")

        outputs: list[dict[str, Any]] = json.loads(f"[{stdout}]")[1:]

        return outputs

    def prePass(self, system: str):
        if system == "":
            return

        PRE_PASS_DIR.mkdir(parents=True, exist_ok=True)

        # Add path to file name to avoid collisions
        parent_key = str(self.model_path.parent).replace(os.sep, "-")
        safe_name = f"{parent_key}-{self.model_path.stem}.sctx"
        path = PRE_PASS_DIR / safe_name

        if _reset_pre_pass_mode() or not os.path.exists(path):
            self.__run_kico_system(self.model_path, path, system)

        self.model_path = path

    def _get_model_info(self) -> dict | None:
        """Lazily compute and cache model metadata."""
        if self._model_info is None:
            sctx_path = self._original_model_path
            if sctx_path.suffix != ".sctx":
                sctx_path = sctx_path.with_suffix(".sctx")

            if _langium_mode() and not _cache_langium_mode():
                # Temporarily compile a langium JSON for metadata extraction
                json_path = sctx_path.parent / ("langium_" + sctx_path.stem + ".json")
                if not json_path.exists():
                    try:
                        self.langium_compile_sctx_to_json(sctx_path, json_path)
                    except RuntimeError:
                        return None

            info = get_model_info(sctx_path)
            if info is not None:  # Only cache when we actually found data
                self._model_info = info
        return self._model_info

    def run(self, inputs: list[dict[str, Any]]):
        result: subprocess.CompletedProcess[str]
        try:
            if (not _langium_mode()) or _cache_langium_mode():
                result = self.__run_json(inputs)
            else:
                result = self.__run_sctx(inputs)

        except Exception as e:
            return [{"status": "error", "error": str(e)}]

        parsed_output = self.parse_interpreter_output(result.stdout)

        if _profile_mode() and not self.no_log:
            model_info = self._get_model_info()
            create_custom_log(
                parsed_output,
                str(self.model_path.name),
                "interpreter",
                model_info=model_info,
            )

        return parsed_output

    def generate_expected(
        self,
        inputs: list[dict[str, Any]],
        variables: list[str],
    ) -> list[dict[str, Any]]:
        """Run kico.jar compiled model tick-by-tick and return filtered outputs.

        Compiles the .sctx file to an ELF executable,
        feeds each input via stdin and parses JSON output from stdout

        Usage in tests:
            # Generate expected output without saving to file
            expected = generate_expected("ABO", inputs, ["A", "B", "O1", "O2"])
            assert runner.run(inputs) == expected
        """

        exe_path: Path = self.model_path.with_suffix(".exe")

        if not exe_path.exists() or _reset_exe_mode():
            self.kico_compile_sctx_to_exe(self.model_path.with_suffix(".sctx"))

        proc = subprocess.Popen(
            [str(exe_path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert proc.stdin is not None
        assert proc.stdout is not None

        # Discard initial state output
        proc.stdout.readline()

        outputs: list[dict[str, Any]] = []
        for i, inp in enumerate(inputs):
            try:
                _ = proc.stdin.write(json.dumps(inp) + "\r\n")
                proc.stdin.flush()
                line = proc.stdout.readline()

                if not line:
                    break

                result = json.loads(line)

            except (json.JSONDecodeError, BrokenPipeError) as e:
                raise RuntimeError(
                    f"Failed to process tick {i} for '{exe_path}': {e}"
                ) from e

            terminated: bool = result.get("_TERM", result.get("terminated", False))
            outputs.append(
                {
                    "terminated": terminated,
                    "variables": {v: result.get(v) for v in variables},
                    "telemetry": {
                        "ticktime": result.get("#ticktime") / 1_000_000
                    },  # KiCo Simulations use nano seconds, we use milliseconds
                }
            )

            if terminated:
                break

        try:
            proc.stdin.close()
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
            proc.wait()

        if _profile_mode() and not self.no_log:
            model_info = self._get_model_info()
            create_custom_log(
                outputs,
                str(self.model_path.name),
                "kico",
                model_info=model_info,
            )

        return outputs

    def add_random_inputs(
        self,
        inputs: list[dict[str, Any]],
        type: str,
        name: str,
        n: int,
        number_range: tuple[int, int] | tuple[float, float] | None = None,
    ) -> list[dict[str, Any]]:
        if len(inputs) < n:
            inputs.extend([{} for _ in range(n - len(inputs))])
        temp = self.__random_input(type, name, n, number_range=number_range)
        for i in range(n):
            inputs[i][name] = temp[i][name]
        return inputs

    def __random_input(
        self,
        type: str,
        name: str,
        n: int,
        number_range: tuple[int, int] | tuple[float, float] | None = None,
    ) -> list[dict[str, Any]]:
        match type:
            case "int":
                if number_range is None:
                    raise ValueError("number_range must be specified for int type")
                return [
                    {
                        name: self.random.randint(
                            int(number_range[0]), int(number_range[1])
                        )
                    }
                    for _ in range(n)
                ]
            case "float":
                if number_range is None:
                    raise ValueError("number_range must be specified for float type")
                return [
                    {name: self.random.uniform(number_range[0], number_range[1])}
                    for _ in range(n)
                ]
            case "bool":
                return [{name: self.random.choice([True, False])} for _ in range(n)]
            case "string":
                if number_range is None:
                    raise ValueError("number_range must be specified for int type")
                return [
                    {
                        name: generate_random_string(
                            self.random.randint(
                                int(number_range[0]), int(number_range[1])
                            ),
                            self.random,
                        )
                    }
                    for _ in range(n)
                ]
            case _:
                return []
