import ast, dis
from jupiter_sba import optimize_workflows

def run_code_audit(code: str) -> dict:
    tree = ast.parse(code)
    co = compile(code, "<audit>", "exec")
    risky = [n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("eval", "exec", "__import__")]
    return {"valid_syntax": True, "ast_nodes": sum(1 for _ in ast.walk(tree)), "bytecode_bytes": len(co.co_code), "risky_calls": risky, "safe": len(risky) == 0}

def run_sba_routing(robots: list, workflows: list) -> dict:
    return optimize_workflows(robots, workflows, max_iterations=100)
