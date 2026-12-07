"""为已套用标准 PIM 目录的项目补齐会话管理入口。"""

import argparse
import os
import re
import sys
from fcntl import LOCK_EX, flock
from pathlib import Path
from tempfile import NamedTemporaryFile

from 项目指引 import register_project


TEMPLATE = Path(__file__).resolve().parent
AI_RECORDS = Path("本机记录/记录/AI记录")
READER = AI_RECORDS / "阅读入口.md"
SESSION_INDEX = AI_RECORDS / "会话/会话索引.md"
ENTRY = (
    f"从[AI 阅读入口]({READER.as_posix()})接续项目工作。"
    f"首次形成值得回查的内容时，在[会话索引]({SESSION_INDEX.as_posix()})登记本会话，"
    "后续按事项更新同一份说明。并行任务分别维护各自的交接停点。项目正文缺少依据时，再查相关会话和成果。"
)


def add_template(source: Path, target: Path) -> None:
    """只补空白模板。并发接入时以先落盘的完整文件为准，保留已有会话资料。"""
    if target.is_file():
        return
    with NamedTemporaryFile(dir=target.parent) as draft:
        draft.write(source.read_bytes())
        draft.flush()
        try:
            os.link(draft.name, target)
        except FileExistsError:
            if not target.is_file():
                raise


def add_index_link(page: Path, index: Path) -> None:
    """在已有导航末尾补齐会话入口，锁内核对相对路径，保留原文和换行格式。"""
    relative = index.relative_to(page.parent)
    with page.open("r+b") as document:
        flock(document, LOCK_EX)
        text = document.read().decode("utf-8-sig")
        links = re.findall(r"\]\(([^)]+)\)", text)
        if any(Path(link.strip("<>").split("#", 1)[0]) == relative for link in links):
            return
        newline = "\r\n" if "\r\n" in text else "\n"
        gap = newline if text.endswith("\n") else newline * 2
        route = f"按事项查找参与会话及其成果，见[会话索引]({relative.as_posix()})。"
        document.write((gap + route + newline).encode("utf-8"))


def connect_sessions(project: Path) -> None:
    """接入标准项目的私有会话目录和导航，再通过共用工具登记项目级提示词。"""
    project = project.resolve(strict=True)
    reader = project / READER
    if project == TEMPLATE or not reader.is_file():
        raise ValueError("请指定已套用项目信息管理的目标项目根目录，核对 AI 阅读入口。")
    index = project / SESSION_INDEX
    form = index.with_name("会话模板.md")
    local_index = project / "本机记录/本机记录索引.md"
    for path in (reader, index, form, local_index):
        if path.resolve() != path:
            raise ValueError(f"路径经过符号链接，请核对实际维护位置：{path}")

    index.parent.mkdir(exist_ok=True)
    for target in (form, index):
        add_template(TEMPLATE / target.relative_to(project), target)
    add_index_link(reader, index)
    if local_index.is_file():
        add_index_link(local_index, index)
    register_project(project, ENTRY)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="已采用标准 PIM 目录的项目根目录")
    args = parser.parse_args()
    try:
        connect_sessions(args.project)
    except (OSError, ValueError) as error:
        sys.exit(f"会话管理接入未完成：{error}")
    print(f"已为 {args.project.resolve()} 接入会话管理。")
