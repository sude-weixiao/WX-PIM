"""为新项目或已有项目接入共享协作入口，并按需补齐本机会话导航。"""

import argparse
import os
import sys
from pathlib import Path

from 协作入口 import (
    CONTINUITY, ENTRY, NAV, PAGES, SHARED, TEMPLATE, add_template, append_links,
    checked_path, review, shared_targets,
)
from 共享核对 import check_versions, declared_ref
from 项目指引 import COORDINATION, INITIALIZATION, MAINTENANCE, register_entry


def register_guides(guides: list, preview: bool) -> None:
    """保留共用指引来源。无 POSIX 文件锁时串行追加同一组缺失段落。"""
    for guide in guides:
        data = guide.read_bytes() if guide.exists() else b""
        text = data.decode("utf-8-sig")
        lines = {line.strip() for line in text.splitlines()}
        # 旧版已登记的长段落保留原位，只补一次本版的协作说明。
        entry = CONTINUITY if ENTRY in lines else ENTRY + CONTINUITY
        sections = [entry, INITIALIZATION, MAINTENANCE, COORDINATION]
        missing = [part for section in sections for part in section.split("\n\n") if part not in lines]
        if not missing:
            continue
        print("拟补指引" if preview else "补指引", guide.name)
        if preview:
            continue
        if os.name == "posix":
            register_entry(guide, entry)
            continue
        if not text.strip():
            missing.insert(0, "# 项目指引")
        elif entry in missing and "## 工作上下文" not in lines:
            missing.insert(0, "## 工作上下文")
        newline = "\r\n" if "\r\n" in text else "\n"
        prefix = "" if not text else "\n" if text.endswith("\n") else "\n\n"
        with guide.open("ab") as stream:
            stream.write((prefix + "\n\n".join(missing) + "\n").replace("\n", newline).encode("utf-8"))


def connect_sessions(project: Path, *, init=False, preview=False, folder=SHARED,
                     overrides=(None, None, None), private=Path("本机记录"), ref=None, last_read=None) -> None:
    """先检查目标与冲突，再补入口。私有资料只在本机目录内补链接，绝不搬入共享区。"""
    project = project.resolve(strict=True)
    if not project.is_dir() or project == TEMPLATE or TEMPLATE in project.parents:
        raise ValueError("请选择模板以外的实际项目目录。")
    nav = checked_path(project, NAV)
    reader = checked_path(project, private / "记录/AI记录/阅读入口.md")
    if not private.parts or private.anchor or ".." in private.parts or private.parts[0].casefold() == ".git":
        raise ValueError("请指定独立的本机记录目录。")
    if (ref is not None or last_read is not None) and not preview:
        raise ValueError("版本参数仅用于 --check 只读核对。")
    comparison_error = None
    if preview:
        if ref == "" or last_read == "":
            raise ValueError("版本参数不能为空。")
        try:
            check_versions(project, private, ref or declared_ref(nav), last_read or "")
        except ValueError as error:
            # 来源暂时不可读时仍可检查本地入口，但不能将部分结果报告为完整核对。
            comparison_error = error
    if init and (folder != SHARED or any(overrides) or private != Path("本机记录")):
        raise ValueError("自定义项目请沿用现有导航，不与 --init 同用。")
    if not init and not nav.is_file() and not reader.is_file():
        if comparison_error:
            raise comparison_error
        if preview and ref:
            print("当前副本没有共享导航或本机入口，请先核对指定来源的项目信息管理.md。")
            return
        raise ValueError("缺少项目信息管理.md 或本机阅读入口。新项目请显式使用 --init。")
    method = checked_path(project, Path("documents/系统/开发指南/项目信息维护.md"))
    targets = shared_targets(project, folder, overrides, private)
    if init and len(targets) != len(PAGES):
        raise ValueError("总入口已有自定义协作正文，请去掉 --init 并核对原有引用。")
    guides = [checked_path(project, Path("AGENTS.md"))]
    override = checked_path(project, Path("AGENTS.override.md"))
    if override.is_file() and override.read_bytes().strip():
        guides.append(override)
    reserved = {str(path).casefold() for path in guides + [override, nav]}
    if any(str(path).casefold() in reserved for path in targets.values()):
        raise ValueError("请将共享正文与项目指引分开。")
    files = {}
    if init:
        for source in sorted((TEMPLATE / "documents").rglob("*.md")):
            relative = source.relative_to(TEMPLATE)
            files[checked_path(project, relative)] = checked_path(TEMPLATE, relative)
        files[nav] = TEMPLATE / NAV
    for title, target in targets.items():
        files[target] = TEMPLATE / SHARED / (title + ".md")
    local = checked_path(project, private / "本机记录索引.md")
    index = reader.parent / "会话/会话索引.md"
    if reader.is_file():
        for path in (index, index.with_name("会话模板.md")):
            destination = checked_path(project, path.relative_to(project))
            files[destination] = TEMPLATE / "本机记录" / path.relative_to(project / private)
    for path in {nav, *guides, reader, local, method, *files}:
        if path.exists():
            path.read_text(encoding="utf-8-sig")
    # 自定义正文沿用总入口，不把私有路径或外部链接复制进其他文件。
    routes = {title: targets.get(title, nav) for title in PAGES}
    for target, source in files.items():
        add_template(source, target, preview, routes if target == index else None)
    if not nav.exists() and not init:
        print("拟新建" if preview else "补建", nav, "请在共享入口补充项目目标及业务、系统正文的真实路径。")
        if not preview:
            with nav.open("x", encoding="utf-8") as stream:
                stream.write("# 项目信息管理\n")
    if nav.is_file():
        append_links(nav, targets, "## 项目协作", preview)
    if reader.is_file():
        for page in (reader, local):
            if page.is_file():
                append_links(page, {"共享入口": nav, "会话索引": index}, "## 接续入口", preview)
    register_guides(guides, preview)
    review(project, [nav, *guides, method, *dict.fromkeys(targets.values())], private)
    if comparison_error:
        raise ValueError(f"本地入口已预览，共享版本未核实。{comparison_error}") from comparison_error
    print("只读预览结束。" if preview else "入口处理结束。", "请核对原有正文、分工与共享范围，按事实完成接入。")


def main() -> None:
    """解析目录及已有正文映射，遇到冲突时保留现场并明确报告。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="已确认的项目根目录")
    parser.add_argument("--init", action="store_true", help="为全新项目补齐标准共享文档和总入口")
    parser.add_argument("--check", action="store_true", help="只读预览缺失入口，有明确共享引用时比较版本")
    parser.add_argument("--ref", help="仅 --check，比较指定的本地 Git 引用或提交，优先于项目声明")
    parser.add_argument("--last-read", help="仅 --check，另比较上次阅读的项目提交")
    parser.add_argument("--shared-dir", type=Path, default=SHARED, help="项目内共享协作目录")
    parser.add_argument("--local-dir", type=Path, default=Path("本机记录"), help="本机记录所在的项目内目录")
    for option, title in zip(("progress", "plan", "decisions"), PAGES):
        parser.add_argument("--" + option, type=Path, help="复用已有的" + title + "相对路径")
    args = parser.parse_args()
    try:
        connect_sessions(args.project, init=args.init, preview=args.check, folder=args.shared_dir,
                         overrides=(args.progress, args.plan, args.decisions), private=args.local_dir,
                         ref=args.ref, last_read=args.last_read)
    except (OSError, ValueError) as error:
        if args.check:
            sys.exit(f"只读核对未完成。{error}")
        sys.exit(f"接入未完成，请核对现场及已列出的改动：{error}")


if __name__ == "__main__":
    main()
