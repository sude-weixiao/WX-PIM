"""将会话补录、维护与协作提示词合入目标项目。WX-WCM 维护本文件，WX-PIM 随模板分发同一份工具。"""

import argparse
import sys
from pathlib import Path


INITIALIZATION = """## 会话记录的初始化与补全

已有项目接入或升级时，由接入会话根据现有分工、交接资料和可查的项目聊天补建初始索引。手工接入后，由首个开始工作的会话补建。分工约定与实际成果分开记录。

每个会话开始或恢复工作时，优先按原聊天链接或稳定标识核对自己的索引条目和说明，改名沿用原条目。根据可核实的历史与成果，主动补齐职责、处理过的事项、重要结论和依据入口。

优先补充影响当前工作和后续协作的内容。已有记录按变化和缺口更新，保留重要依据，避免反复通读相同历史。"""

MAINTENANCE = """## 会话信息的主动维护

每个会话应主动分析自身工作产生的信息，根据实际用途和保留价值，及时维护会话记录及相关项目资料。

工作过程中出现重要变化、形成有效结论或完成阶段性任务时，应及时更新相关信息。任务结束或暂停时，主动检查记录的完整性、准确性和接续条件。

对持续积累的历史信息，应根据有效性、重复程度和保留价值进行整理。合并重复内容，更新失效信息，保留重要决定、必要依据及仍有价值的历史记录。清理范围遵循原始资料保护和维护权限的约定。

多个会话共同参与工作时，各自维护职责范围内的信息，及时更新共享内容，并在使用相关信息时核对其当前有效性。"""

COORDINATION = """## 会话间的信息感知与工作协调

每个会话开始或恢复工作时，应查阅项目会话索引，了解其他会话的职责及涉及内容。

工作过程中，根据实际需要查阅相关会话的记录、成果及原始讨论，充分利用已有信息，避免重复工作。

涉及其他会话正在处理的事项或共享内容时，应主动核对最新进展，明确各自的工作范围，协调相关工作，避免相互覆盖或产生冲突。"""


def register_entry(path: Path, entry: str = "") -> None:
    """在文件锁内补齐阅读入口和会话规范的缺失段落，保留原有指令、编码标记和换行格式。"""
    from fcntl import LOCK_EX, flock

    if path.is_symlink():
        raise ValueError(f"{path.name} 是符号链接，请核对其指向后合并项目入口。")
    with path.open("a+b") as guide:
        flock(guide, LOCK_EX)
        guide.seek(0)
        previous = guide.read().decode("utf-8-sig")
        lines = {line.strip() for line in previous.splitlines()}
        paragraphs = []
        if entry and entry not in lines:
            if previous.strip() and "## 工作上下文" not in lines:
                paragraphs.append("## 工作上下文")
            paragraphs.append(entry)
        for section in (INITIALIZATION, MAINTENANCE, COORDINATION):
            paragraphs.extend(part for part in section.split("\n\n") if part not in lines)
        if not paragraphs:
            return
        if not previous.strip():
            paragraphs.insert(0, "# 项目指引")
        newline = "\r\n" if "\r\n" in previous else "\n"
        prefix = ""
        if previous.strip():
            prefix = "\n" if previous.endswith("\n") else "\n\n"
        additions = prefix + "\n\n".join(paragraphs) + "\n"
        guide.write(additions.replace("\n", newline).encode("utf-8"))


def register_project(project: Path, entry: str = "") -> None:
    """登记项目级会话补录、维护与协作规范，同时补齐已有且生效的覆盖指引。"""
    project = project.resolve(strict=True)
    if not project.is_dir() or project == Path(__file__).resolve().parent:
        raise ValueError("请选择用于实际工作的目标项目目录。")
    override = project / "AGENTS.override.md"
    if override.is_symlink():
        raise ValueError("AGENTS.override.md 是符号链接，请核对其指向后合并项目入口。")
    register_entry(project / "AGENTS.md", entry)
    if override.is_file() and override.read_bytes().strip():
        register_entry(override, entry)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="将会话补录、主动维护和工作协调规范写入指定项目的 AGENTS.md。")
    parser.add_argument("project", type=Path, help="已确认的目标项目根目录")
    args = parser.parse_args()
    try:
        register_project(args.project)
    except (OSError, ValueError) as error:
        sys.exit(f"项目指引登记未完成：{error}")
    print(f"已为 {args.project.resolve()} 登记会话补录、维护与协作规范。")
