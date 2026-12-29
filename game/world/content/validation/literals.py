"""사전 생성 뒤에는 복구할 수 없는 리터럴 중복을 소스 위치와 함께 검사한다."""

import ast


def literal_errors(source, filename):
    issues = []
    for node in ast.walk(ast.parse(source, filename)):
        if not isinstance(node, ast.Dict):
            continue
        lines = {}
        for key in node.keys:
            if key is None:  # ** 병합은 원본 조립 시 검사한다.
                continue
            try:
                identity = ast.literal_eval(key)
                first = lines.setdefault(identity, key)
            except (ValueError, TypeError):
                continue
            if first is not key:
                issues.append(f"{filename}:{key.lineno}: {identity!r} 중복 (최초 {first.lineno}행)")
    return issues
