from pathlib import Path


def html_path(output: Path) -> Path:
    return output if output.suffix.casefold() == ".html" else output.with_suffix(".html")
