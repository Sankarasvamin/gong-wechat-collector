#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 备注：用于批量读取链接来源并调度文章抓取，支持断点续跑和实时进度条。

import argparse
import csv
import random
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

URLS_FILE = "wcurl.md"
DEFAULT_CSV_FILES = ("1-106.csv", "107-222.csv", "223-366.csv")
SUCCESS_LOG = "success.log"
ERROR_LOG = "error.log"
LEGACY_SUCCESS_LOG = "processed.log"
URL_PATTERN = re.compile(r"https://mp\.weixin\.qq\.com/s/[^\s]+")
TYPE_ERROR_MARKERS = (
    "TypeError",
    "NoneType",
    "cannot unpack non-iterable NoneType object",
)


def read_text(path):
    return path.read_text(encoding="utf-8")


def append_line(path, text):
    with path.open("a", encoding="utf-8") as file:
        file.write(f"{text}\n")


def append_error(path, url, reason, output_text):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with path.open("a", encoding="utf-8") as file:
        file.write(f"[{timestamp}] {reason}\n")
        file.write(f"URL: {url}\n")
        if output_text.strip():
            file.write(output_text.rstrip())
            file.write("\n")
        file.write("-" * 80)
        file.write("\n")


def load_success_urls(base_dir):
    success_urls = set()

    for log_name in (SUCCESS_LOG, LEGACY_SUCCESS_LOG):
        log_path = base_dir / log_name
        if not log_path.exists():
            continue

        with log_path.open("r", encoding="utf-8") as file:
            for line in file:
                url = line.strip()
                if url.startswith("https://mp.weixin.qq.com/s/"):
                    success_urls.add(url)

    return success_urls


def extract_urls(markdown_text):
    urls = []
    seen = set()

    for raw_url in URL_PATTERN.findall(markdown_text):
        url = raw_url.strip().rstrip(")]}>.,;\"'")
        if not url or url in seen:
            continue
        seen.add(url)
        urls.append(url)

    return urls


def extract_urls_from_csv(path):
    urls = []
    seen = set()

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        next(reader, None)

        for row in reader:
            if len(row) < 2:
                continue

            url = row[1].strip()
            if not URL_PATTERN.fullmatch(url) or url in seen:
                continue

            seen.add(url)
            urls.append(url)

    return urls


def resolve_source_paths(base_dir, source_args):
    if source_args:
        return [Path(arg).expanduser() if Path(arg).is_absolute() else base_dir / arg for arg in source_args]

    csv_paths = [base_dir / name for name in DEFAULT_CSV_FILES if (base_dir / name).exists()]
    if csv_paths:
        return csv_paths

    markdown_path = base_dir / URLS_FILE
    if markdown_path.exists():
        return [markdown_path]

    return []


def load_urls_from_sources(paths):
    urls = []
    seen = set()

    for path in paths:
        if not path.exists():
            print(f"警告: 来源文件不存在，已跳过: {path}", file=sys.stderr)
            continue

        if path.suffix.lower() == ".csv":
            source_urls = extract_urls_from_csv(path)
        else:
            source_urls = extract_urls(read_text(path))

        for url in source_urls:
            if url in seen:
                continue
            seen.add(url)
            urls.append(url)

    return urls


def resolve_collector_script(base_dir):
    candidates = [
        base_dir / "scripts" / "wechat_collector.py",
        base_dir / "wechat_collector.py",
    ]

    for script_path in candidates:
        if script_path.exists():
            return script_path

    raise FileNotFoundError(
        "未找到 wechat_collector.py，请检查 scripts/wechat_collector.py 或当前目录下的文件。"
    )


def build_command(script_path, url):
    return [
        sys.executable,
        str(script_path),
        url,
        "--mode",
        "enhanced",
        "--format",
        "both",
    ]


def extract_title(output_text):
    match = re.search(r"✅ 标题:\s*(.+)", output_text)
    if match:
        return match.group(1).strip()
    return None


def detect_failure(result):
    output_text = "\n".join(part for part in (result.stdout, result.stderr) if part)

    if result.returncode != 0:
        return False, f"子进程退出码非 0: {result.returncode}", output_text

    for marker in TYPE_ERROR_MARKERS:
        if marker in output_text:
            return False, f"输出中检测到异常关键字: {marker}", output_text

    if re.search(r"\bNone\b", output_text) and ("Traceback" in output_text or "错误" in output_text):
        return False, "输出中检测到 None 相关异常", output_text

    return True, "", output_text


def print_subprocess_output(output_text):
    if not output_text.strip():
        return

    print("子进程输出开始")
    print(output_text.rstrip())
    print("子进程输出结束")


def sleep_with_message(seconds, reason):
    if seconds <= 0:
        return
    print(f"\n休眠 {seconds} 秒: {reason}")
    time.sleep(seconds)


def format_duration(seconds):
    seconds = max(int(seconds), 0)
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def truncate_text(text, max_length=36):
    if not text:
        return ""
    if len(text) <= max_length:
        return text
    return f"{text[:max_length - 1]}…"


def build_progress_line(total_count, success_count, failure_count, skipped_count, current_label, start_time):
    processed_count = success_count + failure_count + skipped_count
    ratio = processed_count / total_count if total_count else 0
    filled = min(int(ratio * 24), 24)
    bar = f"[{'#' * filled}{'-' * (24 - filled)}]"
    elapsed = max(time.time() - start_time, 0.001)
    speed = processed_count / elapsed
    remaining = max(total_count - processed_count, 0)
    eta_seconds = int(remaining / speed) if speed > 0 else 0

    return (
        f"\r{bar} {ratio * 100:6.2f}% "
        f"{processed_count}/{total_count} "
        f"S:{success_count} F:{failure_count} K:{skipped_count} "
        f"{speed:.2f}项/秒 ETA {format_duration(eta_seconds)} "
        f"{truncate_text(current_label)}"
    )


def refresh_progress(total_count, success_count, failure_count, skipped_count, current_label, start_time):
    line = build_progress_line(
        total_count,
        success_count,
        failure_count,
        skipped_count,
        current_label,
        start_time,
    )
    sys.stdout.write(line)
    sys.stdout.flush()


def finish_progress_line():
    sys.stdout.write("\n")
    sys.stdout.flush()


def sleep_with_progress(seconds, reason, total_count, success_count, failure_count, skipped_count, start_time):
    if seconds <= 0:
        return

    end_time = time.time() + seconds
    while True:
        remaining = max(int(round(end_time - time.time())), 0)
        refresh_progress(
            total_count,
            success_count,
            failure_count,
            skipped_count,
            f"{reason} 剩余{remaining:02d}秒",
            start_time,
        )
        if remaining <= 0:
            break
        time.sleep(min(1, end_time - time.time()))


def summarize(total_count, success_count, failure_count, skipped_count):
    print("\n处理完成")
    print(f"总链接数: {total_count}")
    print(f"成功数: {success_count}")
    print(f"失败数: {failure_count}")
    print(f"跳过数: {skipped_count}")


def parse_args():
    parser = argparse.ArgumentParser(
        description="批量处理微信文章链接，支持 Markdown 和 CSV 来源文件。"
    )
    parser.add_argument(
        "sources",
        nargs="*",
        help="来源文件路径；不传时默认优先使用 1-106.csv、107-222.csv、223-366.csv",
    )
    parser.add_argument("--min-sleep", type=int, default=8, help="每篇文章之间的最短休眠秒数")
    parser.add_argument("--max-sleep", type=int, default=15, help="每篇文章之间的最长休眠秒数")
    parser.add_argument("--short-pause-every", type=int, default=5, help="每成功处理多少篇触发一次短休眠")
    parser.add_argument("--short-pause-seconds", type=int, default=30, help="短休眠秒数")
    parser.add_argument("--long-pause-every", type=int, default=20, help="每成功处理多少篇触发一次长休眠")
    parser.add_argument("--long-pause-seconds", type=int, default=300, help="长休眠秒数")
    return parser.parse_args()


def main():
    args = parse_args()
    base_dir = Path(__file__).resolve().parent
    success_log_path = base_dir / SUCCESS_LOG
    error_log_path = base_dir / ERROR_LOG

    if args.min_sleep > args.max_sleep:
        print("错误: --min-sleep 不能大于 --max-sleep", file=sys.stderr)
        sys.exit(1)

    source_paths = resolve_source_paths(base_dir, args.sources)
    if not source_paths:
        print(
            f"错误: 未找到可用来源文件。默认会查找 {', '.join(DEFAULT_CSV_FILES)} 或 {URLS_FILE}",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        collector_script = resolve_collector_script(base_dir)
    except FileNotFoundError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        sys.exit(1)

    urls = load_urls_from_sources(source_paths)
    if not urls:
        print("错误: 来源文件中未提取到有效的微信文章链接。", file=sys.stderr)
        sys.exit(1)

    success_urls = load_success_urls(base_dir)
    total_count = len(urls)
    success_count = 0
    failure_count = 0
    skipped_count = 0
    start_time = time.time()

    print(f"当前解释器: {sys.executable}")
    print(f"来源文件数: {len(source_paths)}")
    for path in source_paths:
        print(f"来源文件: {path}")
    print(f"采集脚本: {collector_script}")
    print(f"共提取到 {total_count} 个链接")
    print(f"已记录成功链接 {len(success_urls)} 个")

    try:
        for index, url in enumerate(urls, start=1):
            refresh_progress(
                total_count,
                success_count,
                failure_count,
                skipped_count,
                f"准备处理 {index}/{total_count}",
                start_time,
            )
            if url in success_urls:
                skipped_count += 1
                refresh_progress(
                    total_count,
                    success_count,
                    failure_count,
                    skipped_count,
                    f"跳过 {index}/{total_count}",
                    start_time,
                )
                continue

            refresh_progress(
                total_count,
                success_count,
                failure_count,
                skipped_count,
                f"抓取 {index}/{total_count}",
                start_time,
            )
            command = build_command(collector_script, url)
            result = subprocess.run(
                command,
                cwd=base_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )

            is_success, reason, output_text = detect_failure(result)
            title = extract_title(output_text)
            finish_progress_line()
            if title:
                print(f"识别标题: {title}")

            print_subprocess_output(output_text)

            if is_success:
                append_line(success_log_path, url)
                success_urls.add(url)
                success_count += 1
                print(f"结果: 成功，已写入 {SUCCESS_LOG}")
            else:
                failure_count += 1
                append_error(error_log_path, url, reason, output_text)
                print(f"结果: 失败，已写入 {ERROR_LOG}", file=sys.stderr)

            refresh_progress(
                total_count,
                success_count,
                failure_count,
                skipped_count,
                f"完成 {index}/{total_count}",
                start_time,
            )
            sleep_with_progress(
                random.randint(args.min_sleep, args.max_sleep),
                "基础随机间隔",
                total_count,
                success_count,
                failure_count,
                skipped_count,
                start_time,
            )

            if is_success:
                if args.long_pause_every > 0 and success_count % args.long_pause_every == 0:
                    sleep_with_progress(
                        args.long_pause_seconds,
                        f"长保护休眠",
                        total_count,
                        success_count,
                        failure_count,
                        skipped_count,
                        start_time,
                    )
                elif args.short_pause_every > 0 and success_count % args.short_pause_every == 0:
                    sleep_with_progress(
                        args.short_pause_seconds,
                        f"短保护休眠",
                        total_count,
                        success_count,
                        failure_count,
                        skipped_count,
                        start_time,
                    )
    except KeyboardInterrupt:
        finish_progress_line()
        print("\n检测到手动中断，输出当前统计结果。", file=sys.stderr)
        summarize(total_count, success_count, failure_count, skipped_count)
        sys.exit(130)

    finish_progress_line()
    summarize(total_count, success_count, failure_count, skipped_count)


if __name__ == "__main__":
    main()
