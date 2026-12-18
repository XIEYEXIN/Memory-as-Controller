"""Parse the complete service CLI with the installed vLLM without starting the model."""

import shlex
from pathlib import Path

from vllm.entrypoints.openai.cli_args import make_arg_parser, validate_parsed_serve_args
from vllm.tool_parsers import ToolParserManager
from vllm.utils.argparse_utils import FlexibleArgumentParser

args = shlex.split(
    (Path(__file__).with_name("serve.sh").read_text().split("api_server ", 1)[1])
    .replace("\\\n", " ")
    .replace("$PORT", "19860")
)
options = make_arg_parser(FlexibleArgumentParser()).parse_args(args)
validate_parsed_serve_args(options)
parser = ToolParserManager.get_tool_parser(options.tool_call_parser)
print(options.served_model_name, options.attention_backend, options.enable_auto_tool_choice, parser.__name__)
