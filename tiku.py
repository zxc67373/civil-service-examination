#!/usr/bin/env python3
"""公务员行测真题 · 命令行刷题

用法:
  python3 tiku.py               # 交互菜单
  python3 tiku.py --module 判断推理 --year 2024
  python3 tiku.py --random 10
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sqlite3
import sys
from pathlib import Path

DB = Path("/root/civil-service-examination/bank/tiku.db")
CHECK = "✅"
_img_idx: dict[str, str] | None = None

# ── 终端能力 ──────────────────────────────────────────
def supports_color() -> bool:
    return sys.stdout.isatty()


def c(text: str, code: str) -> str:
    if not supports_color():
        return text
    return f"\033[{code}m{text}\033[0m"


def bold(t: str) -> str:
    return c(t, "1")


def green(t: str) -> str:
    return c(t, "32")


def red(t: str) -> str:
    return c(t, "31")


def yellow(t: str) -> str:
    return c(t, "33")


def cyan(t: str) -> str:
    return c(t, "36")


def dim(t: str) -> str:
    return c(t, "2")


# ── 公式图 → 文本 ─────────────────────────────────────
FORMULA_TEXT = Path("/root/civil-service-examination/bank/formula_text.json")
_formula_text: dict[str, str] | None = None


def _load_formula_text() -> dict[str, str]:
    global _formula_text
    if _formula_text is None:
        if FORMULA_TEXT.is_file():
            try:
                _formula_text = json.loads(FORMULA_TEXT.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                _formula_text = {}
        else:
            _formula_text = {}
    return _formula_text


def _formula_quality(v: str) -> bool:
    """判断公式文本是否可信可用（防止乱码污染题目）。

    可信：数字/百分比、算术式、单字母变量、含中文的常见公式。
    不可信：连续乱码字母（如 ynay、aa7、=.xa3(2）。
    """
    v = v.strip()
    if not v:
        return False
    if len(v) > 40:  # 过长基本是识别错乱
        return False
    # 单个安全符号：→ − = % < > 等
    if len(v) == 1 and v in "→←↑↓−—+=-*/×÷<>≈≤≥=%π°√":
        return True
    # 字母嵌在数字中间 = 乱码（如 49q6061）
    if re.search(r"\d[a-z]\d", v):
        return False
    # 百分比 / 纯数字（可带比较符）：如 3.4%、55、≥20
    if re.fullmatch(r"[≈<>=≤≥]*\d+(?:\.\d+)?%?", v):
        return True
    # 纯算术表达式（无字母）：如 35+13=48、(8329-420)/420
    if re.fullmatch(r"[0-9+\-*/×÷=<>≈.()%°√π ]+", v):
        return True
    # 单个字母数字：x、y、a、5 等
    if len(v) == 1 and v.isalnum():
        return True
    # 单字母变量参与的表达式：x=33-6、1350×0.2×(1+a)
    # 去掉孤立单字母后若是纯算术，且原串无 3+ 连续字母
    stripped = re.sub(r"(?<![a-z])[a-z](?![a-z])", "", v)
    if not re.search(r"[a-z]{3,}", v) and stripped and re.fullmatch(
        r"[0-9+\-*/×÷=<>≈.()%°√π ]+", stripped
    ):
        return True
    # 中文公式：如 =现期量/(1+r)、增长率=（现期-基期）/基期
    if re.search(r"[一-鿿]", v) and re.search(r"[=/()×÷+\-]", v):
        if not re.search(r"[a-z]{3,}", re.sub(r"[一-鿿]", "", v)):
            return True
    return False


def formula_to_text(fname: str) -> str | None:
    """公式图文件名 → 可信文本；无映射或不可信返回 None。"""
    text = _load_formula_text().get(fname, "").strip()
    if not _formula_quality(text):
        return None
    return text


# ── 题图 → 文本（人工看图标注） ─────────────────────
IMG_TEXT = Path("/root/civil-service-examination/bank/img_text.json")
_img_text: dict[str, str] | None = None


def _load_img_text() -> dict[str, str]:
    global _img_text
    if _img_text is None:
        if IMG_TEXT.is_file():
            try:
                _img_text = json.loads(IMG_TEXT.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                _img_text = {}
        else:
            _img_text = {}
    return _img_text


def img_to_text(fname: str) -> str | None:
    """题图文件名 → 人工标注文本；无标注返回 None。"""
    text = _load_img_text().get(fname, "").strip()
    return text or None


def render_markup(text: str) -> str:
    """渲染占位符（纯文本，无图片渲染）：
    - {{tex:xx}} 公式 → 可信文本内联；不可信显示〔式〕
    - {{img:xx}} 题图 → 标注文本内联；无标注显示〔图〕
    """
    if not text:
        return ""

    def repl_tex(m: re.Match) -> str:
        t = formula_to_text(m.group(1))
        if t is not None:
            return cyan(t) if supports_color() else t
        return dim("〔式〕") if supports_color() else "〔式〕"

    def repl_img(m: re.Match) -> str:
        t = img_to_text(m.group(1))
        if t is not None:
            return cyan(t) if supports_color() else t
        return dim("〔图〕") if supports_color() else "〔图〕"

    out = re.sub(r"\{\{tex:([^}]+)\}\}", repl_tex, text)
    out = re.sub(r"\{\{img:([^}]+)\}\}", repl_img, out)
    # 清理多余空白
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out


def strip_checks(opt_text: str) -> str:
    return opt_text.replace(CHECK, "").strip()


# ── 数据访问 ──────────────────────────────────────────
def connect() -> sqlite3.Connection:
    if not DB.exists():
        sys.exit(f"题库不存在: {DB}，请先运行 parse_bank.py")
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def list_modules(conn) -> list[tuple[str, int]]:
    return conn.execute(
        "SELECT module, COUNT(*) n FROM questions WHERE answer!='' GROUP BY module ORDER BY module"
    ).fetchall()


def list_years(conn, module: str | None = None) -> list[tuple[str, int]]:
    if module:
        return conn.execute(
            "SELECT year, COUNT(*) n FROM questions WHERE answer!='' AND module=? "
            "GROUP BY year ORDER BY year",
            (module,),
        ).fetchall()
    return conn.execute(
        "SELECT year, COUNT(*) n FROM questions WHERE answer!='' AND year!='' "
        "GROUP BY year ORDER BY year"
    ).fetchall()


def list_papers(conn, module: str, year: str) -> list[tuple[str, int]]:
    return conn.execute(
        "SELECT paper, COUNT(*) n FROM questions WHERE answer!='' AND module=? AND year=? "
        "GROUP BY paper ORDER BY paper",
        (module, year),
    ).fetchall()


COMPLETE_ONLY = True   # 默认只刷信息完整的题（题干/选项无未解析图形）


def fetch_questions(
    conn,
    module: str | None = None,
    year: str | None = None,
    paper: str | None = None,
    limit: int | None = None,
    shuffle: bool = True,
) -> list[sqlite3.Row]:
    sql = "SELECT * FROM questions WHERE answer!=''"
    args: list = []
    if COMPLETE_ONLY:
        sql += " AND img_unresolved=0"
    if module:
        sql += " AND module=?"
        args.append(module)
    if year:
        sql += " AND year=?"
        args.append(year)
    if paper:
        sql += " AND paper=?"
        args.append(paper)
    sql += " ORDER BY paper, idx_in_paper"
    rows = conn.execute(sql, args).fetchall()
    rows = list(rows)
    if shuffle:
        random.shuffle(rows)
    if limit:
        rows = rows[:limit]
    return rows


# ── 交互 ──────────────────────────────────────────────
def prompt(msg: str) -> str:
    try:
        return input(msg).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return "q"


def choose(title: str, options: list[tuple[str, object]]) -> object | None:
    """返回所选 value；返回 None 表示返回/退出。"""
    print()
    print(bold(f"══ {title} ══"))
    for i, (label, _v) in enumerate(options, 1):
        print(f"  {cyan(str(i))}. {label}")
    print(f"  {cyan('b')}. 返回上一级")
    print(f"  {cyan('q')}. 退出")
    while True:
        raw = prompt("请选择: ")
        if raw.lower() == "q":
            return "QUIT"
        if raw.lower() == "b":
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][1]
        print(red("输入无效，请重试"))


def show_question(q: sqlite3.Row, no: int, total: int) -> str | None:
    """出题并收答案。返回 'QUIT' / 答案字母 / None(跳过)。"""
    print()
    print(bold(f"┌── 第 {no}/{total} 题 ──"))
    meta = []
    if q["year"]:
        meta.append(str(q["year"]))
    if q["region"]:
        meta.append(str(q["region"]))
    if q["module"]:
        meta.append(str(q["module"]))
    if q["qtype"]:
        meta.append(str(q["qtype"]))
    if meta:
        print(dim("│ " + " · ".join(meta)))
    if q["paper"]:
        print(dim("│ " + str(q["paper"])))

    material = q["material"] or ""
    if material.strip():
        print(cyan("│ 【材料】"))
        print(render_markup(material))
        print()

    stem = render_markup(q["stem"] or "")
    print(bold("│ 题干:"))
    for line in stem.splitlines():
        print("│ " + line)

    opts = json.loads(q["options_json"] or "{}")
    print()
    for k in sorted(opts):
        body = render_markup(strip_checks(opts[k]))
        # 多行选项缩进
        lines = body.splitlines() or [""]
        print(f"│ {cyan(k)}. {lines[0]}")
        for ln in lines[1:]:
            print(f"│    {ln}")

    print(dim("└" + "─" * 40))
    valid = sorted(opts.keys()) or ["A", "B", "C", "D"]
    print(dim(f"输入 {'/'.join(valid)} 作答 · s 跳过 · ? 看答案 · q 退出"))

    while True:
        raw = prompt("答案> ").strip().lower()
        if raw == "q":
            return "QUIT"
        if raw == "s":
            return None
        if raw in ("?", "show", "ans", "answer"):
            return "SHOW"
        if raw.upper() in valid:
            return raw.upper()
        print(red(f"请输入 {'/'.join(valid)} / s / ? / q"))


def reveal(q: sqlite3.Row) -> None:
    ans = q["answer"]
    opts = json.loads(q["options_json"] or "{}")
    print()
    print(green(f"✔ 正确答案: {ans}"))
    if ans in opts:
        print(f"   {ans}. {strip_checks(opts[ans])}")
    analysis = q["analysis"] or ""
    if analysis:
        print(cyan("【解析】"))
        print(render_markup(analysis))
    print()


def quiz_loop(
    conn,
    rows: list[sqlite3.Row],
) -> dict:
    total = len(rows)
    correct = wrong = skipped = 0
    wrong_list: list[sqlite3.Row] = []

    for i, q in enumerate(rows, 1):
        r = show_question(q, i, total)
        if r == "QUIT":
            break
        if r is None:
            skipped += 1
            print(dim("已跳过"))
            continue
        if r == "SHOW":
            reveal(q)
            valid = sorted(json.loads(q["options_json"] or "{}").keys()) or list("ABCD")
            while True:
                raw = prompt("你的答案> ").strip().lower()
                if raw == "q":
                    r = "QUIT"
                    break
                if raw.upper() in valid:
                    r = raw.upper()
                    break
                if raw == "s":
                    r = None
                    break
                print(red(f"请输入 {'/'.join(valid)} / s / q"))
            if r == "QUIT":
                break
            if r is None:
                skipped += 1
                continue

        ans = q["answer"]
        if r == ans:
            correct += 1
            print(green(f"✔ 正确（{r}）"))
        else:
            wrong += 1
            wrong_list.append(q)
            print(red(f"✘ 错误 · 你的 {r} · 正确 {ans}"))
            reveal(q)

    # 小结
    done = correct + wrong
    print()
    print(bold("══ 本组成绩 ══"))
    print(f"  正确 {green(str(correct))} · 错误 {red(str(wrong))} · 跳过 {dim(str(skipped))}")
    if done:
        print(f"  正确率 {bold(f'{100*correct/done:.1f}%')}  （{correct}/{done}）")
    if wrong_list:
        print(yellow(f"  错题 {len(wrong_list)} 道已记录，可进入错题重练"))
    print()
    return {"correct": correct, "wrong": wrong, "skipped": skipped, "wrong_ids": [q["id"] for q in wrong_list]}


# ── 菜单 ──────────────────────────────────────────────
def menu_main(conn) -> None:
    global COMPLETE_ONLY
    while True:
        print()
        print(bold("════════ 公务员行测 · 真题刷题 ══════"))
        print(f"  题库: {DB}")
        n = conn.execute("SELECT COUNT(*) FROM questions WHERE answer!=''").fetchone()[0]
        nc = conn.execute("SELECT COUNT(*) FROM questions WHERE answer!='' AND img_unresolved=0").fetchone()[0]
        mode = "仅完整题" if COMPLETE_ONLY else "全部题(含图形占位)"
        print(f"  可刷题目: {bold(str(nc if COMPLETE_ONLY else n))} 道  "
              f"{dim(f'[模式: {mode}]')}")
        print()
        print(f"  {cyan('1')}. 按模块 + 年份刷真题")
        print(f"  {cyan('2')}. 按模块随机刷题")
        print(f"  {cyan('3')}. 全库随机刷题")
        print(f"  {cyan('4')}. 指定试卷逐题刷")
        print(f"  {cyan('5')}. 错题重练（本次会话）")
        print(f"  {cyan('6')}. 查看题库统计")
        print(f"  {cyan('7')}. 切换题目范围（完整题 / 全部题）")
        print(f"  {cyan('q')}. 退出")
        raw = prompt("选择> ")
        if raw == "q":
            print("再见，刷题愉快！")
            return
        if raw == "1":
            if menu_module_year(conn) == "QUIT":
                return
        elif raw == "2":
            if menu_random_module(conn) == "QUIT":
                return
        elif raw == "3":
            n_in = prompt("随机抽几题? [10] ")
            k = int(n_in) if n_in.isdigit() else 10
            rows = fetch_questions(conn, limit=k, shuffle=True)
            if rows and quiz_loop(conn, rows) == "QUIT":
                return
        elif raw == "4":
            if menu_paper(conn) == "QUIT":
                return
        elif raw == "5":
            if wrong_pool and menu_wrong(conn, wrong_pool) == "QUIT":
                return
            if not wrong_pool:
                print(yellow("本次会话还没有错题"))
        elif raw == "6":
            menu_stats(conn)
        elif raw == "7":
            COMPLETE_ONLY = not COMPLETE_ONLY
            print(green(f"已切换为: {'仅完整题' if COMPLETE_ONLY else '全部题(含图形占位)'}"))
        else:
            print(red("无效选择"))


wrong_pool: list[int] = []


def menu_module_year(conn) -> str | None:
    mods = list_modules(conn)
    if not mods:
        print(red("无数据"))
        return None
    mv = choose(
        "选择模块（刷题类型）",
        [(f"{m}  ({n} 题)", m) for m, n in mods],
    )
    if mv == "QUIT":
        return "QUIT"
    if mv is None:
        return None
    module = mv

    years = list_years(conn, module)
    if not years:
        print(red("该模块无年份数据"))
        return None
    yv = choose(
        f"{module} · 选择年份（真题）",
        [(f"{y} 年  ({n} 题)", y) for y, n in years],
    )
    if yv == "QUIT":
        return "QUIT"
    if yv is None:
        return None
    year = yv

    # 可选：整年随机 or 指定试卷
    av = choose(
        f"{module} {year} · 出题方式",
        [
            ("整年随机抽题", "rand"),
            ("按试卷顺序刷（选试卷）", "paper"),
        ],
    )
    if av == "QUIT":
        return "QUIT"
    if av is None:
        return None

    if av == "paper":
        papers = list_papers(conn, module, year)
        if not papers:
            print(red("无试卷"))
            return None
        pv = choose(
            f"{module} {year} · 选择试卷",
            [(f"{p}  ({n} 题)", p) for p, n in papers],
        )
        if pv == "QUIT":
            return "QUIT"
        if pv is None:
            return None
        rows = fetch_questions(conn, module=module, year=year, paper=pv, shuffle=False)
    else:
        kn = prompt("抽几题? [全部] ")
        limit = int(kn) if kn.isdigit() else None
        rows = fetch_questions(conn, module=module, year=year, limit=limit, shuffle=True)

    if not rows:
        print(yellow("没有匹配的题目"))
        return None
    print(bold(f"\n开始: {module} · {year} · {len(rows)} 题"))
    result = quiz_loop(conn, rows)
    wrong_pool.extend(result.get("wrong_ids", []))
    if result == "QUIT":
        return "QUIT"
    return None


def menu_random_module(conn) -> str | None:
    mods = list_modules(conn)
    mv = choose("选择模块", [(f"{m}  ({n} 题)", m) for m, n in mods])
    if mv == "QUIT":
        return "QUIT"
    if mv is None:
        return None
    kn = prompt("抽几题? [10] ")
    k = int(kn) if kn.isdigit() else 10
    rows = fetch_questions(conn, module=mv, limit=k, shuffle=True)
    if rows:
        result = quiz_loop(conn, rows)
        wrong_pool.extend(result.get("wrong_ids", []))
        if result == "QUIT":
            return "QUIT"
    return None


def menu_paper(conn) -> str | None:
    mods = list_modules(conn)
    mv = choose("选择模块", [(f"{m}", m) for m, n in mods])
    if mv == "QUIT":
        return "QUIT"
    if mv is None:
        return None
    years = list_years(conn, mv)
    yv = choose("选择年份", [(y, y) for y, n in years])
    if yv == "QUIT":
        return "QUIT"
    if yv is None:
        return None
    papers = list_papers(conn, mv, yv)
    pv = choose("选择试卷", [(f"{p} ({n}题)", p) for p, n in papers])
    if pv == "QUIT":
        return "QUIT"
    if pv is None:
        return None
    rows = fetch_questions(conn, module=mv, year=yv, paper=pv, shuffle=False)
    if rows:
        result = quiz_loop(conn, rows)
        wrong_pool.extend(result.get("wrong_ids", []))
        if result == "QUIT":
            return "QUIT"
    return None


def menu_wrong(conn, ids: list[int]) -> str | None:
    if not ids:
        print(yellow("无错题"))
        return None
    uniq = list(dict.fromkeys(ids))
    kn = prompt(f"错题 {len(uniq)} 道，重练几题? [全部] ")
    k = int(kn) if kn.isdigit() else len(uniq)
    placeholders = ",".join("?" * len(uniq))
    rows = conn.execute(
        f"SELECT * FROM questions WHERE id IN ({placeholders})", uniq
    ).fetchall()
    rows = list(rows)
    random.shuffle(rows)
    rows = rows[:k]
    result = quiz_loop(conn, rows)
    # 更新池：去掉做对的
    if result.get("wrong_ids"):
        wrong_pool.extend(result["wrong_ids"])
    return "QUIT" if result == "QUIT" else None


def menu_stats(conn) -> None:
    print()
    print(bold("══ 题库统计 ══"))
    print(f"{'模块':<16}{'题量':>8}")
    for row in conn.execute(
        "SELECT module, COUNT(*) n FROM questions GROUP BY module ORDER BY n DESC"
    ):
        print(f"  {row['module']:<14}{row['n']:>8}")
    total = conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
    print(f"  {'合计':<14}{total:>8}")
    print()
    print(f"{'年份':<8}{'题量':>8}")
    for row in conn.execute(
        "SELECT year, COUNT(*) n FROM questions WHERE year!='' GROUP BY year ORDER BY year"
    ):
        print(f"  {row['year']:<6}{row['n']:>8}")
    papers = conn.execute("SELECT COUNT(DISTINCT paper) FROM questions").fetchone()[0]
    print(f"\n  试卷数: {papers}")
    no_ans = conn.execute("SELECT COUNT(*) FROM questions WHERE answer=''").fetchone()[0]
    if no_ans:
        print(f"  缺答案: {no_ans}")


def main() -> int:
    ap = argparse.ArgumentParser(description="公务员行测真题刷题 CLI")
    ap.add_argument("--module", help="模块名，如 判断推理")
    ap.add_argument("--year", help="年份，如 2024")
    ap.add_argument("--paper", help="试卷名")
    ap.add_argument("--random", type=int, metavar="N", help="随机抽 N 题")
    ap.add_argument("--list", action="store_true", help="仅列出模块/年份")
    args = ap.parse_args()

    conn = connect()

    if args.list:
        print("模块:")
        for m, n in list_modules(conn):
            print(f"  {m}: {n}")
        print("年份:")
        for y, n in list_years(conn):
            print(f"  {y}: {n}")
        return 0

    # 直接指定参数 → 单组刷题
    if args.module or args.year or args.random:
        if args.random:
            rows = fetch_questions(
                conn, module=args.module, year=args.year, limit=args.random, shuffle=True
            )
        else:
            rows = fetch_questions(
                conn,
                module=args.module,
                year=args.year,
                paper=args.paper,
                shuffle=bool(args.random),
            )
        if not rows:
            print("没有匹配的题目")
            return 1
        print(bold(f"共 {len(rows)} 题"))
        quiz_loop(conn, rows)
        return 0

    # 交互菜单
    try:
        menu_main(conn)
    except KeyboardInterrupt:
        print("\n再见！")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
