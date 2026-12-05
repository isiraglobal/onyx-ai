#!/usr/bin/env python3
"""Deterministic math and financial calculation helper for ONYX ICM stages.

Usage:
  python3 _tools/calc.py eval "1250 * 12 - 4000"
  python3 _tools/calc.py margin --revenue 10000 --cost 3500
  python3 _tools/calc.py sum 120 340 540
"""

import argparse
import ast
import json
import operator
import sys
from typing import Any

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _safe_eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_safe_eval(node.operand))
    raise ValueError(f"Unsupported expression node: {type(node).__name__}")


def eval_expr(expr: str) -> float:
    """Safely evaluate an arithmetic expression without exec/eval."""
    tree = ast.parse(expr.strip(), mode="eval")
    return round(_safe_eval(tree), 6)


def main(argv: Any = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic calculator for ONYX.")
    parser.add_argument("--json", action="store_true", help="Emit strict JSON to stdout")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_eval = sub.add_parser("eval", help="Evaluate arithmetic expression")
    p_eval.add_argument("expression", help="Arithmetic expression, e.g. '100 * 1.15'")

    p_sum = sub.add_parser("sum", help="Sum a list of numbers")
    p_sum.add_argument("numbers", nargs="+", type=float)

    p_margin = sub.add_parser("margin", help="Compute gross profit and margin %")
    p_margin.add_argument("--revenue", type=float, required=True)
    p_margin.add_argument("--cost", type=float, required=True)

    args = parser.parse_args(argv)
    if args.cmd == "eval":
        val = round(eval_expr(args.expression), 6)
        if args.json:
            print(json.dumps({"tool": "calc", "cmd": "eval", "expression": args.expression, "result": val}))
        else:
            print(val)
    elif args.cmd == "sum":
        val = round(sum(args.numbers), 6)
        if args.json:
            print(json.dumps({"tool": "calc", "cmd": "sum", "numbers": args.numbers, "result": val}))
        else:
            print(val)
    elif args.cmd == "margin":
        if args.revenue == 0:
            if args.json:
                print(json.dumps({"tool": "calc", "cmd": "margin", "error": "revenue cannot be zero"}))
            else:
                print("ERROR: revenue cannot be zero", file=sys.stderr)
            return 1
        profit = round(args.revenue - args.cost, 4)
        margin_pct = round((profit / args.revenue) * 100.0, 2)
        if args.json:
            print(json.dumps({
                "tool": "calc",
                "cmd": "margin",
                "revenue": args.revenue,
                "cost": args.cost,
                "profit": profit,
                "margin_pct": margin_pct,
            }))
        else:
            print(f"profit={profit} margin_pct={margin_pct}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
