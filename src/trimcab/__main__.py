import argparse
from pathlib import Path
import sys

from trimcab.studio.actions import ACTIONS, run
from trimcab.studio.journal import Journal
from trimcab.studio.transport import BODY_LIMIT, request_data, server
from trimcab.values import Fault, json_text
from trimcab.workloads import (all_scenarios, bench, corrupt, demo, equivalent_chunkings,
                               listen_wide, loop_session, manual_audition, retake_refusal)


def parser():
    cli = argparse.ArgumentParser(prog="python -m trimcab")
    cli.add_argument("--state", default="trimcab.json")
    commands = cli.add_subparsers(dest="command", required=True)
    action = commands.add_parser("act")
    action.add_argument("operation", choices=sorted(ACTIONS))
    form = action.add_mutually_exclusive_group()
    form.add_argument("--json", default="{}")
    form.add_argument("--input")
    online = commands.add_parser("serve")
    online.add_argument("--host", default="127.0.0.1")
    online.add_argument("--port", type=int, default=22110)
    commands.add_parser("demo")
    commands.add_parser("flow")
    commands.add_parser("equivalent")
    commands.add_parser("loop-session")
    commands.add_parser("manual")
    wide = commands.add_parser("listen-wide")
    wide.add_argument("--audition", default="wide-request")
    commands.add_parser("retake-refusal")
    timed = commands.add_parser("bench")
    timed.add_argument("--trials", type=int, default=1000)
    faulty = commands.add_parser("fuzz")
    faulty.add_argument("--seed", type=int, default=79)
    faulty.add_argument("--trials", type=int, default=80)
    return cli


def read_action(args):
    if args.input is None:
        return request_data(args.json.encode("utf-8"))
    if args.input == "-":
        return request_data(sys.stdin.buffer.read(BODY_LIMIT + 1))
    with Path(args.input).open("rb") as stream:
        return request_data(stream.read(BODY_LIMIT + 1))


def main(argv=None):
    args = parser().parse_args(argv)
    workbench = Journal(args.state)
    try:
        match args.command:
            case "serve":
                with server(workbench, args.host, args.port) as application:
                    application.serve_forever()
                return 0
            case "act":
                result = run(workbench, args.operation, read_action(args))
            case "demo":
                result = demo(workbench)
            case "flow":
                result = all_scenarios(workbench)
            case "equivalent":
                result = equivalent_chunkings(workbench)
            case "loop-session":
                result = loop_session(workbench)
            case "manual":
                result = manual_audition(workbench)
            case "listen-wide":
                result = listen_wide(workbench, audition=args.audition)
            case "retake-refusal":
                result = retake_refusal(workbench)
            case "bench":
                result = bench(args.trials)
            case "fuzz":
                result = corrupt(args.seed, args.trials)
    except (Fault, OSError) as exc:
        print(json_text({"error": str(exc)}), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 0
    print(json_text(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
