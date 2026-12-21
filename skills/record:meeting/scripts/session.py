"""Local meeting journal. The assistant supplies notes and final Markdown via stdin."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import sys
import tempfile
from datetime import datetime

ROOT = Path("/Users/wangyaxin/Desktop/HXYworkdir/会议纪要")
LOG = "实时笔记.md"
STEPS = {
    "note": {"记录中": "记录中"},
    "pause": {"记录中": "已暂停"},
    "resume": {"已暂停": "记录中"},
    "stop": {"记录中": "待整理", "已暂停": "待整理"},
    "finish": {"待整理": "已完成"},
}


def now():
    return datetime.now().astimezone()


def append(path, content):
    with path.open("a", encoding="utf-8") as out:
        out.write(content)
        out.flush()
        os.fsync(out.fileno())


def start(title):
    title = re.sub(r'[/:\x00-\x1f\\]', '-', title).strip()[:52] or '会议'
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    base = now().strftime("%Y-%m-%d %H%M%S ") + title
    for i in range(1000):
        folder = ROOT / (base if not i else f"{base} ({i+1})")
        try:
            folder.mkdir(mode=0o700)
        except FileExistsError:
            continue
        append(folder / LOG, f"# {title}\n\n记录开始于 {now():%Y-%m-%d %H:%M:%S %z}\n")
        (folder / '.state').write_text('记录中', encoding='utf-8')
        return folder
    raise SystemExit("无法分配新目录")


def minutes_name(folder):
    # A pre-update finish may have published its file before recording completion.
    if (folder / "会议纪要.md").exists():
        return "会议纪要.md"
    try:
        started = datetime.strptime(folder.name[:17], "%Y-%m-%d %H%M%S")
    except ValueError:
        sys.exit("目录缺少记录开始时间，请核对本场会议目录")
    return started.strftime("%Y-%m-%d %H时%M分的会议纪要.md")


def publish(folder, name, text, replace=False):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, delete=False) as f:
        tmp = Path(f.name)
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    try:
        if replace:
            tmp.replace(folder / name)
        else:
            os.link(tmp, folder / name)
    finally:
        tmp.unlink(missing_ok=True)


def run(action, target):
    if action == 'start':
        print(start(target))
        return
    folder = Path(target).resolve()
    if folder.parent != ROOT.resolve() or not (folder / '.state').is_file():
        sys.exit('需要本次会议的目录路径')
    body = sys.stdin.read().strip() if action in ('note', 'finish') else ''
    if action in ('note', 'finish') and not body:
        sys.exit('空内容，未写入')
    with (folder / LOG).open('r', encoding='utf-8') as log:
        fcntl.flock(log, fcntl.LOCK_EX)
        state = (folder / '.state').read_text(encoding='utf-8').strip()
        if action == 'status':
            print(state, folder)
            print(log.read()[-1800:])
            return
        if state not in STEPS[action]:
            sys.exit(f'{state}，无法执行 {action}')
        new = STEPS[action][state]
        if action == 'finish':
            final = folder / minutes_name(folder)
            if not final.exists():
                publish(folder, final.name, body + '\n')
            if final.read_text(encoding='utf-8') != body + '\n':
                sys.exit('已有不同版本的会议纪要，未覆盖')
        label = new if action != 'note' else '记录'
        append(folder / LOG, f"\n## {now():%Y-%m-%d %H:%M:%S} · {label}\n" + (f"\n{body}\n" if action == 'note' else ''))
        if state != new:
            publish(folder, '.state', new, replace=True)
        print(new, final if action == 'finish' else folder / LOG)


if __name__ == '__main__':
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument('action', choices=['start', 'status', *STEPS])
    cli.add_argument('target', help='start 用标题，其余用会议目录绝对路径')
    args = cli.parse_args()
    run(args.action, args.target)
