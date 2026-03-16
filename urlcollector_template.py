import csv
import json
import time

import requests

# 备注：这是脱敏后的模板文件，公开上传前保留占位符即可。
TOKEN = "请填入微信公众号后台 token"
FAKEID = "请填入目标公众号 fakeid"
TOTAL_COUNT = 0
OUTPUT_FILE = "nandong_articles.csv"

HEADERS = {
    "accept": "*/*",
    "accept-language": "zh-CN,zh;q=0.9",
    "referer": (
        "https://mp.weixin.qq.com/cgi-bin/appmsg"
        "?t=media/appmsg_edit_v2&action=edit&isNew=1&type=77&createType=0&token={token}"
    ).format(token=TOKEN),
    "user-agent": "Mozilla/5.0",
    "x-requested-with": "XMLHttpRequest",
}

COOKIES = {
    # 备注：请在这里填入自己的微信公众号后台 Cookies。
}


def fetch_data(begin):
    url = "https://mp.weixin.qq.com/cgi-bin/appmsgpublish"
    params = {
        "sub": "list",
        "begin": str(begin),
        "count": "5",
        "fakeid": FAKEID,
        "type": "101_1",
        "free_publish_type": "1",
        "sub_action": "list_ex",
        "token": TOKEN,
        "lang": "zh_CN",
        "f": "json",
        "ajax": "1",
    }

    response = requests.get(url, headers=HEADERS, cookies=COOKIES, params=params, timeout=10)
    response.raise_for_status()
    res_json = response.json()

    if res_json.get("base_resp", {}).get("ret") != 0:
        raise RuntimeError(f"微信接口返回异常: {res_json.get('base_resp')}")

    inner_data = json.loads(res_json.get("publish_page", "{}"))
    return inner_data.get("publish_list", [])


def main():
    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(["日期", "标题", "链接"])

        count = 0
        for begin in range(0, TOTAL_COUNT, 5):
            publish_list = fetch_data(begin)
            for item in publish_list:
                info = json.loads(item.get("publish_info", "{}"))
                for article in info.get("appmsgex", []):
                    date = time.strftime("%Y-%m-%d", time.localtime(article.get("create_time")))
                    writer.writerow([date, article.get("title"), article.get("link")])
                    count += 1

            time.sleep(3)

    print(f"导出完成，共保存 {count} 条到 {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
