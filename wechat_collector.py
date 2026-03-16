#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 备注：用于抓取单篇微信公众号文章，并同时生成 Markdown 与 HTML 文件。
"""
微信公众号文章采集器 - 增强版
结合 requests + BeautifulSoup 和 Scrapling 两种方案
支持：轻量模式 / 增强反爬模式 / 图片下载 / JSON 输出
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import urljoin

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    print("错误: 请先安装依赖: pip install requests beautifulsoup4 lxml")
    sys.exit(1)

# 可选的 Scrapling 依赖
SCRAPLING_AVAILABLE = False
SCRAPLING_IMPORT_ERROR = ""
try:
    from scrapling import Fetcher
    SCRAPLING_AVAILABLE = True
except Exception as exc:
    SCRAPLING_IMPORT_ERROR = str(exc)


HEADER_TAGS = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
TEXT_TAGS = {'p', 'blockquote', 'li'}
CONTAINER_TAGS = {'section', 'div', 'article', 'main', 'aside', 'ul', 'ol'}
SKIP_TAGS = {'script', 'style', 'noscript'}


def clean_text(text):
    """清理文本中的多余空白"""
    if not text:
        return ""
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def get_image_url(img_tag, source_url):
    """从图片标签中提取可下载的图片地址"""
    img_url = img_tag.get('data-src') or img_tag.get('src') or img_tag.get('src_url')
    if not img_url:
        return None
    return urljoin(source_url, img_url)


def build_image_list(content_div, source_url):
    """提取正文中的图片并去重"""
    image_urls = []
    seen = set()

    for img in content_div.find_all('img'):
        img_url = get_image_url(img, source_url)
        if not img_url or img_url in seen:
            continue
        seen.add(img_url)
        image_urls.append({
            'index': len(image_urls) + 1,
            'url': img_url,
            'local_path': None,
        })

    return image_urls


def append_text_block(blocks, block_type, text, level=None):
    """追加文本块，并去掉连续重复的段落/标题"""
    text = clean_text(text)
    if not text:
        return

    block = {'type': block_type, 'text': text}
    if level is not None:
        block['level'] = level

    if blocks:
        previous = blocks[-1]
        comparable_keys = {'type', 'text', 'level'}
        if all(previous.get(key) == block.get(key) for key in comparable_keys):
            return

    blocks.append(block)


def append_image_block(blocks, image_lookup, image_url):
    """按正文顺序追加图片块，并避免连续重复插入"""
    if not image_url:
        return

    img_info = image_lookup.get(image_url)
    if not img_info:
        return

    if blocks and blocks[-1].get('type') == 'image' and blocks[-1].get('image_index') == img_info['index']:
        return

    blocks.append({
        'type': 'image',
        'image_index': img_info['index'],
    })


def render_leaf_element(element, source_url, image_lookup, blocks):
    """处理叶子节点，提取图片与文本"""
    for img_tag in element.find_all('img'):
        append_image_block(blocks, image_lookup, get_image_url(img_tag, source_url))

    if element.name in HEADER_TAGS:
        append_text_block(blocks, 'heading', element.get_text(' ', strip=True), int(element.name[1]))
        return

    append_text_block(blocks, 'paragraph', element.get_text(' ', strip=True))


def walk_content_tree(node, source_url, image_lookup, blocks):
    """递归遍历正文 DOM，只输出叶子文本块，避免 section 嵌套重复"""
    for child in node.children:
        tag_name = getattr(child, 'name', None)
        if not tag_name:
            continue

        if tag_name in SKIP_TAGS:
            continue

        if tag_name == 'img':
            append_image_block(blocks, image_lookup, get_image_url(child, source_url))
            continue

        if tag_name in HEADER_TAGS or tag_name in TEXT_TAGS:
            render_leaf_element(child, source_url, image_lookup, blocks)
            continue

        if tag_name in CONTAINER_TAGS:
            walk_content_tree(child, source_url, image_lookup, blocks)
            continue

        nested_blocks = child.find(HEADER_TAGS | TEXT_TAGS | CONTAINER_TAGS | {'img'})
        if nested_blocks:
            walk_content_tree(child, source_url, image_lookup, blocks)
            continue

        render_leaf_element(child, source_url, image_lookup, blocks)


def build_content_blocks(content_div, source_url, images):
    """构建按正文顺序排列的内容块"""
    image_lookup = {img['url']: img for img in images}
    blocks = []
    walk_content_tree(content_div, source_url, image_lookup, blocks)
    return blocks


def render_markdown(title, author, publish_time, source_url, extracted_at, blocks):
    """将内容块渲染为 Markdown"""
    md_content = [
        f"# {title}\n",
        f"\n**作者**：{author}",
    ]

    if publish_time:
        md_content.append(f"\n**发布时间**：{publish_time}")

    md_content.extend([
        f"\n**原文链接**：{source_url}",
        f"\n**抓取时间**：{extracted_at}",
        "\n---\n",
    ])

    for block in blocks:
        if block['type'] == 'heading':
            level = min(max(block.get('level', 2), 1), 6)
            md_content.append(f"\n{'#' * level} {block['text']}\n")
        elif block['type'] == 'image':
            md_content.append(f"\n![图片](images/image_{block['image_index']:03d}.jpg)\n")
        else:
            md_content.append(f"{block['text']}\n")

    return ''.join(md_content)


def render_html(title, author, publish_time, source_url, extracted_at, blocks):
    """将内容块渲染为 HTML"""
    article_body = []

    for block in blocks:
        if block['type'] == 'heading':
            level = min(max(block.get('level', 2), 1), 6)
            article_body.append(f"<h{level}>{escape(block['text'])}</h{level}>")
        elif block['type'] == 'image':
            article_body.append(
                "<figure>"
                f"<img src=\"images/image_{block['image_index']:03d}.jpg\" alt=\"文章配图 {block['image_index']}\" loading=\"lazy\">"
                "</figure>"
            )
        else:
            article_body.append(f"<p>{escape(block['text'])}</p>")

    publish_html = f"<div><strong>发布时间：</strong>{escape(publish_time)}</div>" if publish_time else ""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{escape(title)}</title>
  <style>
    :root {{
      color-scheme: light;
      --page-bg: #f5f1e8;
      --card-bg: #fffdf8;
      --text-main: #2b2118;
      --text-muted: #6f6257;
      --line: #d8ccb9;
      --accent: #975c2e;
    }}
    * {{
      box-sizing: border-box;
    }}
    body {{
      margin: 0;
      font-family: "PingFang SC", "Helvetica Neue", sans-serif;
      background:
        radial-gradient(circle at top, rgba(151, 92, 46, 0.08), transparent 35%),
        linear-gradient(180deg, #f9f4eb 0%, var(--page-bg) 100%);
      color: var(--text-main);
      line-height: 1.8;
    }}
    main {{
      max-width: 880px;
      margin: 48px auto;
      padding: 0 20px 48px;
    }}
    article {{
      background: var(--card-bg);
      border: 1px solid var(--line);
      border-radius: 24px;
      padding: 36px 28px;
      box-shadow: 0 24px 80px rgba(56, 35, 20, 0.08);
    }}
    h1 {{
      margin: 0 0 18px;
      font-size: clamp(30px, 4vw, 42px);
      line-height: 1.25;
    }}
    .meta {{
      display: grid;
      gap: 6px;
      margin-bottom: 28px;
      padding-bottom: 20px;
      border-bottom: 1px solid var(--line);
      color: var(--text-muted);
      font-size: 15px;
    }}
    h2, h3, h4, h5, h6 {{
      margin-top: 30px;
      margin-bottom: 14px;
      color: var(--accent);
      line-height: 1.35;
    }}
    p {{
      margin: 0 0 16px;
      font-size: 17px;
      white-space: pre-wrap;
    }}
    figure {{
      margin: 24px 0;
    }}
    img {{
      display: block;
      width: 100%;
      height: auto;
      border-radius: 18px;
      border: 1px solid rgba(151, 92, 46, 0.15);
      background: #fff;
    }}
    a {{
      color: var(--accent);
      word-break: break-all;
    }}
    @media (max-width: 640px) {{
      main {{
        margin: 24px auto;
        padding: 0 14px 24px;
      }}
      article {{
        padding: 24px 18px;
        border-radius: 18px;
      }}
      p {{
        font-size: 16px;
      }}
    }}
  </style>
</head>
<body>
  <main>
    <article>
      <h1>{escape(title)}</h1>
      <section class="meta">
        <div><strong>作者：</strong>{escape(author)}</div>
        {publish_html}
        <div><strong>原文链接：</strong><a href="{escape(source_url)}" target="_blank" rel="noopener noreferrer">{escape(source_url)}</a></div>
        <div><strong>抓取时间：</strong>{escape(extracted_at)}</div>
      </section>
      {''.join(article_body)}
    </article>
  </main>
</body>
</html>
"""


def get_wechat_article_basic(url, timeout=30):
    """轻量级提取 - 使用 requests + BeautifulSoup"""
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=timeout)
        response.encoding = 'utf-8'
        
        if response.status_code != 200:
            return None, f"HTTP {response.status_code}"
        
        return response.text, None
    except Exception as e:
        return None, str(e)


def get_wechat_article_scrapling(url, timeout=30):
    """增强反爬模式 - 使用 Scrapling"""
    if not SCRAPLING_AVAILABLE:
        detail = SCRAPLING_IMPORT_ERROR or "未知导入错误"
        return None, f"Scrapling 不可用: {detail}"
    
    try:
        fetcher = Fetcher(
            auto_match=True,
            stealthy_headers=True,
            follow_redirects=True
        )
        response = fetcher.get(url)
        
        if response.status != 200:
            return None, f"HTTP {response.status}"

        html_content = getattr(response, 'html_content', None)
        if callable(html_content):
            html_content = html_content()

        if not html_content:
            body = getattr(response, 'body', None)
            if isinstance(body, bytes):
                html_content = body.decode('utf-8', errors='ignore')
            elif isinstance(body, str):
                html_content = body

        if not html_content:
            text_content = getattr(response, 'text', None)
            if text_content is not None:
                html_content = str(text_content)

        if not html_content:
            return None, "Scrapling 响应中未获取到 HTML 内容"

        return html_content, None
    except Exception as e:
        return None, str(e)


def parse_wechat_article(html_content, source_url):
    """解析微信文章内容"""
    if not html_content or not isinstance(html_content, (str, bytes)):
        return None

    soup = BeautifulSoup(html_content, 'lxml')
    
    # 提取标题
    title_tag = soup.find('h1', class_='rich_media_title')
    if not title_tag:
        title_tag = soup.find('title')
    title = clean_text(title_tag.get_text()) if title_tag else "未命名文章"
    # 清理标题中的非法字符
    title = re.sub(r'[\\/:*?"<>|]', '', title)
    
    # 提取作者
    author_tag = soup.find('span', class_='rich_media_meta_nickname')
    author = clean_text(author_tag.get_text()) if author_tag else "未知作者"
    
    # 提取发布时间
    time_tag = soup.find('em', id='publish_time') or soup.find('span', id='publish_time')
    publish_time = clean_text(time_tag.get_text()) if time_tag else ""
    
    # 提取正文内容 - 多种选择器尝试
    content_div = (
        soup.find('div', id='js_content') or
        soup.find('div', class_='rich_media_content') or
        soup.find('div', id='js_article')
    )
    
    if not content_div:
        return None
    
    image_urls = build_image_list(content_div, source_url)
    blocks = build_content_blocks(content_div, source_url, image_urls)
    extracted_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    return {
        'title': title,
        'author': author,
        'publish_time': publish_time,
        'content': render_markdown(title, author, publish_time, source_url, extracted_at, blocks),
        'html_content': render_html(title, author, publish_time, source_url, extracted_at, blocks),
        'content_text': '\n'.join(
            block['text'] for block in blocks if block['type'] in {'heading', 'paragraph'}
        ),
        'blocks': blocks,
        'images': image_urls,
        'url': source_url,
        'extracted_at': extracted_at
    }


def download_images(images, save_dir, article_title, author, headers, timestamp):
    """下载图片到最终目录: wechat_articles/公众号名/images/"""
    if not images:
        return
    
    # 直接创建最终目录
    author_folder = get_author_folder_name(author)
    images_dir = Path(save_dir) / 'wechat_articles' / author_folder / 'images'
    images_dir.mkdir(parents=True, exist_ok=True)
    
    # 文章标题前缀（用于区分不同文章的图片）
    safe_title_prefix = re.sub(r'[^\w\u4e00-\u9fff]', '', article_title)[:8]
    
    for img_info in images:
        try:
            # 使用文章标题前缀 + 时间戳 + 序号，避免多篇文章图片冲突
            img_name = f"{safe_title_prefix}_{timestamp}_{img_info['index']:03d}.jpg"
            img_path = images_dir / img_name
            
            resp = requests.get(img_info['url'], headers=headers, timeout=30)
            if resp.status_code == 200:
                with open(img_path, 'wb') as f:
                    f.write(resp.content)
                img_info['local_path'] = str(img_path)
                print(f"  ✅ 下载图片 {img_info['index']}/{len(images)}: {img_name}")
            else:
                print(f"  ❌ 图片下载失败: {resp.status_code}")
        except Exception as e:
            print(f"  ❌ 图片下载错误: {e}")
        
        time.sleep(0.5)  # 避免请求过快


def get_author_folder_name(author):
    """获取公众号/作者目录名"""
    if author and author != "未知作者":
        return author
    return "未知公众号"


def build_image_reference_map(article_data):
    """构建图片占位名到最终文件名的映射"""
    image_refs = {}
    for img_info in article_data['images']:
        placeholder_name = f"image_{img_info['index']:03d}.jpg"
        final_name = Path(img_info['local_path']).name if img_info.get('local_path') else placeholder_name
        image_refs[placeholder_name] = final_name
    return image_refs


def replace_image_references(content, image_refs):
    """替换 Markdown/HTML 中的图片引用"""
    for placeholder_name, final_name in image_refs.items():
        content = content.replace(placeholder_name, final_name)
    return content


def save_article(article_data, base_dir, author, timestamp):
    """同时保存 Markdown 与 HTML 到对应目录"""
    author_folder = get_author_folder_name(author)
    safe_title = re.sub(r'[^\w\u4e00-\u9fff\-]', '_', article_data['title'])[:50]
    timestamp_str = article_data['extracted_at'].replace(':', '-').replace(' ', '_')
    
    md_path = Path(base_dir) / 'wechat_articles' / author_folder / f"{safe_title}-{timestamp_str}.md"
    html_path = md_path.with_suffix('.html')
    md_path.parent.mkdir(parents=True, exist_ok=True)

    image_refs = build_image_reference_map(article_data)
    markdown_content = replace_image_references(article_data['content'], image_refs)
    html_content = replace_image_references(article_data['html_content'], image_refs)

    with open(md_path, 'w', encoding='utf-8') as file:
        file.write(markdown_content)

    with open(html_path, 'w', encoding='utf-8') as file:
        file.write(html_content)
    
    return str(md_path), str(html_path)


def main():
    parser = argparse.ArgumentParser(description='微信公众号文章采集器')
    parser.add_argument('url', help='微信公众号文章URL')
    parser.add_argument('--output', '-o', help='输出目录 (默认: 当前目录)')
    parser.add_argument('--mode', choices=['light', 'enhanced'], default='light',
                       help='模式: light=轻量快速, enhanced=增强反爬 (默认: light)')
    parser.add_argument('--format', choices=['json', 'markdown', 'both'], default='both',
                       help='输出格式: 是否打印 JSON；保存文件时会同时生成 Markdown 和 HTML (默认: both)')
    parser.add_argument('--no-images', action='store_true', help='不下载图片')
    parser.add_argument('--json-only', action='store_true', help='仅输出JSON，不保存文件')
    
    args = parser.parse_args()
    
    url = args.url
    output_dir = args.output or os.getcwd()
    
    print(f"🚀 开始抓取微信公众号文章...")
    print(f"📍 URL: {url}")
    print(f"📁 输出目录: {output_dir}")
    print(f"⚡ 模式: {'增强反爬' if args.mode == 'enhanced' else '轻量快速'}")
    print()
    
    # 获取页面内容
    if args.mode == 'enhanced':
        print("🔄 使用增强反爬模式 (Scrapling)...")
        html_content, error = get_wechat_article_scrapling(url)
        if error:
            print(f"❌ 增强模式获取失败: {error}")
            print("🔄 回退到轻量快速模式 (requests)...")
            html_content, error = get_wechat_article_basic(url)
            if error:
                print(f"❌ 轻量模式也失败: {error}")
                sys.exit(1)
    else:
        print("🔄 使用轻量快速模式 (requests)...")
        html_content, error = get_wechat_article_basic(url)
        if error:
            print(f"❌ 轻量模式获取失败: {error}")
            print("🔄 尝试增强反爬模式...")
            html_content, error = get_wechat_article_scrapling(url)
            if error:
                print(f"❌ 增强模式也失败: {error}")
                sys.exit(1)

    if not html_content:
        print("❌ 获取页面失败: 未获取到有效 HTML")
        sys.exit(1)
    
    # 解析内容
    print("📝 解析文章内容...")
    article_data = parse_wechat_article(html_content, url)
    
    if not article_data:
        print("❌ 解析文章失败")
        sys.exit(1)
    
    print(f"✅ 标题: {article_data['title']}")
    print(f"👤 作者: {article_data['author']}")
    print(f"📷 图片数: {len(article_data['images'])}")

    # 统一提前生成时间戳，避免无图片文章在保存阶段变量未定义
    timestamp = int(datetime.now().timestamp())
    
    # 下载图片
    if not args.no_images and article_data['images']:
        print("\n📥 下载图片...")
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        download_images(
            article_data['images'],
            output_dir,
            article_data['title'],
            article_data['author'],
            headers,
            timestamp
        )
        print(f"\n✅ 共下载 {len(article_data['images'])} 张图片")
    
    # 保存文件
    save_path = None
    html_path = None
    if not args.json_only:
        print("\n💾 保存文章...")
        save_path, html_path = save_article(article_data, output_dir, article_data['author'], timestamp)
        print(f"✅ Markdown 已保存到: {save_path}")
        print(f"✅ HTML 已保存到: {html_path}")
    
    # 输出 JSON
    if args.format in ['json', 'both'] or args.json_only:
        # 清理 local_path 用于输出
        for img in article_data['images']:
            if img.get('local_path'):
                img['local_path'] = str(Path(img['local_path']).name)
        
        result = {
            'success': True,
            'title': article_data['title'],
            'author': article_data['author'],
            'publish_time': article_data['publish_time'],
            'url': article_data['url'],
            'content_length': len(article_data['content_text']),
            'images_count': len(article_data['images']),
            'markdown_file': save_path if not args.json_only else None,
            'html_file': html_path if not args.json_only else None,
            'content_text': article_data['content_text'][:500] if args.json_only else None
        }
        
        print("\n" + "="*50)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    
    print("\n✨ 完成!")


if __name__ == '__main__':
    main()
