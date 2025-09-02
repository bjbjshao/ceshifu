#!/usr/bin/env python
# cron:40 7,21 * * *
# new Env("科研通签到")
# coding=utf-8

# 标准库导入
import os
import re
import random
import time
import datetime
from typing import Dict, Any, Iterator, List

# 第三方库导入
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from cachetools import cached, TTLCache

# 本地模块导入
from sendNotify import send  # 消息通知模块


class Logger:
    """日志管理系统"""
    def __init__(self):
        self.logs: List[str] = []
        self.start_time = time.time()
        
    def log(self, message: str, level: str = "info", account_index: int = None) -> None:
        """记录带时间戳和级别的日志"""
        # 获取北京时间
        utc_now = datetime.datetime.utcnow()
        beijing_time = utc_now + datetime.timedelta(hours=8)
        timestamp = beijing_time.strftime("%Y-%m-%d %H:%M:%S")
        
        level_icons = {
            "info": "ℹ️",
            "success": "✅",
            "error": "❌",
            "warning": "⚠️",
            "debug": "🔍"
        }
        
        icon = level_icons.get(level, "ℹ️")
        prefix = f"[账号{account_index}] " if account_index is not None else ""
        log_message = f"[{timestamp}] {icon} {prefix}{message}"
        
        print(log_message)
        self.logs.append(log_message)
    
    def get_elapsed_time(self) -> float:
        """获取运行耗时"""
        return round(time.time() - self.start_time, 2)
    
    def get_log_content(self) -> str:
        """获取所有日志内容"""
        return "\n".join(self.logs)
    
    def clear_logs(self) -> None:
        """清空日志"""
        self.logs.clear()


logger = Logger()


def generate_interval() -> float:
    """生成1-5秒随机请求间隔"""
    interval = random.uniform(1, 5)
    logger.log(f"生成请求间隔: {interval:.2f}秒", "debug")
    return interval


# 缓存配置（1小时更新）
ua_cache = TTLCache(maxsize=100, ttl=3600)

@cached(ua_cache)
def generate_user_agent(platform: str) -> str:
    """生成随机用户代理字符串"""
    try:
        current_year = datetime.datetime.now().year
        major_version = random.randint(120, current_year - 2010 + 120)
        
        templates = {
            'desktop': {
                'chrome': f'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{major_version}.0.0.0 Safari/537.36',
                'firefox': f'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:{major_version}.0) Gecko/20100101 Firefox/{major_version}.0',
                'edge': f'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{major_version}.0.0.0 Safari/537.36 Edg/{major_version}.0.0.0'
            },
            'mobile': {
                'chrome': f'Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{major_version}.0.0.0 Mobile Safari/537.36',
                'firefox': f'Mozilla/5.0 (Android 13; Mobile; rv:{major_version}.0) Gecko/{major_version}.0 Firefox/{major_version}.0',
                'edge': f'Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{major_version}.0.0.0 Mobile Safari/537.36 EdgA/{major_version}.0.0.0'
            }
        }
        
        browser_type = random.choice(['chrome', 'firefox', 'edge'])
        ua = templates[platform][browser_type]
        logger.log(f"生成UA: {ua}", "debug")
        return ua
    except Exception as e:
        logger.log(f"UA生成异常: {str(e)}", "error")
        return 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36'


def get_headers(cookie: str) -> Dict[str, str]:
    """生成随机化请求头"""
    try:
        is_mobile = random.choice([True, False])
        user_agent = generate_user_agent('mobile' if is_mobile else 'desktop')

        chrome_match = re.search(r'Chrome/(\d+\.\d+\.\d+\.\d+)', user_agent)
        chrome_version = chrome_match.group(1) if chrome_match else '125.0.0.0'
        edge_version = chrome_version.split('.')[0] + '.0.0.0'

        x_forwarded_for = f'{random.randint(60, 220)}.{random.randint(1, 255)}.{random.randint(1, 255)}.{random.randint(1, 255)}'

        headers = {
            'authority': 'www.ablesci.com',
            'accept': 'application/json, text/javascript, */*; q=0.01',
            'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6',
            'cache-control': 'no-cache',
            'cookie': cookie,
            'dnt': str(random.randint(0, 1)),
            'pragma': 'no-cache',
            'referer': 'https://www.ablesci.com/',
            'sec-ch-ua': f'"Chromium";v="{chrome_version.split(".")[0]}", "Microsoft Edge";v="{edge_version.split(".")[0]}", "Not-A.Brand";v="99"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': ['Windows', 'Linux', 'macOS'][random.randint(0, 2)],
            'sec-fetch-dest': 'empty',
            'sec-fetch-mode': 'cors',
            'sec-fetch-site': 'same-origin',
            'user-agent': user_agent,
            'x-requested-with': 'XMLHttpRequest',
            'x-forwarded-for': x_forwarded_for,
            'x-real-ip': x_forwarded_for
        }
        
        # 随机化headers顺序
        keys = list(headers.keys())
        random.shuffle(keys)
        
        shuffled_headers = {k: headers[k] for k in keys}
        logger.log("请求头生成完成", "debug")
        return shuffled_headers
        
    except Exception as e:
        logger.log(f"请求头生成失败: {str(e)}", "error")
        return {}


def create_session(retries: int = 3) -> requests.Session:
    """创建带重试机制的HTTP会话"""
    session = requests.Session()
    retry = Retry(
        total=retries,
        backoff_factor=0.5,
        status_forcelist=[500, 502, 503, 504]
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount('http://', adapter)
    session.mount('https://', adapter)
    logger.log(f"创建会话，重试次数: {retries}", "debug")
    return session


def ablesci(cookie: str, account_index: int) -> Dict[str, Any]:
    """执行签到操作"""
    url = "https://www.ablesci.com/user/sign"
    logger.log("开始执行签到", "info", account_index)
    
    try:
        session = create_session()
        headers = get_headers(cookie)
        
        logger.log("发送签到请求...", "debug", account_index)
        response = session.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        
        logger.log("签到请求成功", "success", account_index)
        result = response.json()
        
        if result.get('code') == 0:
            logger.log(f"签到成功: {result.get('msg', '')}", "success", account_index)
        elif "已经签到" in result.get('msg', '') or "已签到" in result.get('msg', ''):
            logger.log(f"今日已签到: {result.get('msg', '')}", "info", account_index)
        else:
            logger.log(f"签到失败: {result.get('msg', '')}", "error", account_index)
            
        return result
        
    except requests.exceptions.RequestException as e:
        logger.log(f"网络请求失败: {str(e)}", "error", account_index)
        return {'code': -1, 'msg': '网络请求失败'}
    except Exception as e:
        logger.log(f"签到过程异常: {str(e)}", "error", account_index)
        return {'code': -1, 'msg': '系统异常'}


def ablesci_index(cookie: str, account_index: int) -> Dict[str, str]:
    """获取用户主页信息"""
    url = "https://www.ablesci.com/my/home"
    logger.log("获取用户信息", "info", account_index)
    
    try:
        session = create_session()
        headers = get_headers(cookie)
        
        response = session.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        html = response.text

        # 提取标题和用户信息
        title_match = re.search(r'<title.*?>(.+?)</title>', html)
        points_match = re.search(r'<span style="color: #FF7200;.*?>(.+?)</span>', html)
        
        title = title_match.group(1) if title_match else "未知用户"
        points = points_match.group(1) if points_match else "0"
        
        logger.log(f"用户信息获取成功: {title}, 积分: {points}", "success", account_index)
        
        return {
            'title': title,
            'points': points,
            'raw_html': html
        }
        
    except requests.exceptions.RequestException as e:
        logger.log(f"主页请求失败: {str(e)}", "error", account_index)
        return {'title': '请求失败', 'points': '0', 'raw_html': ''}
    except Exception as e:
        logger.log(f"用户信息获取异常: {str(e)}", "error", account_index)
        return {'title': '解析失败', 'points': '0', 'raw_html': ''}


def cookies() -> Iterator[str]:
    """从环境变量解析cookie配置"""
    cookie_env = os.environ.get('ABLESCICOOKIE', '')
    if not cookie_env.strip():
        logger.log("环境变量ABLESCICOOKIE未设置或为空！", "error")
        return
    
    cookies_list = cookie_env.splitlines()
    pattern = re.compile(r'^(cookie\d+=)?(.+?)$', re.MULTILINE)
    valid_count = 0
    
    for i, entry in enumerate(cookies_list, 1):
        entry = entry.strip()
        if not entry:
            continue
            
        match = pattern.search(entry)
        if match:
            cookie_content = match.group(2).strip() if match.group(2) else match.group(1).strip()
            if cookie_content:
                valid_count += 1
                logger.log(f"找到有效cookie配置 #{i}", "success")
                yield cookie_content
        else:
            logger.log(f"Cookie格式错误: {entry}", "warning")
    
    if valid_count == 0:
        logger.log("未找到任何有效的cookie配置", "error")


def extract_chinese(html_content: str) -> str:
    """从HTML内容提取中文字段"""
    try:  
        paragraphs = re.findall(r'<(?:p|div)[^>]*>(.*?)</(?:p|div)>', html_content, flags=re.IGNORECASE | re.DOTALL)
        chinese_pattern = re.compile(r'[\u4e00-\u9fa5\d，。！？；：、（）《》【】「」"''—…a-zA-Z.]+')
        
        cleaned_paragraphs = [
            ''.join(chinese_pattern.findall(re.sub(r'<[^>]+>', '', p)))
            for p in paragraphs
        ]
        
        result = '\n'.join([p for p in cleaned_paragraphs if p])
        return result if result else "暂无签到历史信息"
    
    except Exception as e:
        logger.log(f"中文提取失败: {str(e)}", "error")
        return "信息提取失败"


if __name__ == "__main__":
    logger.log("=" * 50)
    logger.log("科研通签到任务开始", "info")
    logger.log("=" * 50)
    
    content = "科研通签到结果\n" + "=" * 26 + "\n"
    cookies_found = False
    total_accounts = 0
    success_accounts = 0
    
    for i, cookie in enumerate(cookies(), 1):
        cookies_found = True
        total_accounts += 1
        
        logger.log(f"开始处理第 {i} 个账号", "info", i)
        
        # 随机间隔避免请求过于频繁
        interval = generate_interval()
        logger.log(f"等待 {interval:.2f} 秒后继续", "debug", i)
        time.sleep(interval)
        
        # 获取用户信息
        profile = ablesci_index(cookie, i)
        
        # 执行签到
        result = ablesci(cookie, i)
        
        # 构建结果内容
        content += f"\n账号 {i}: {profile['title']}\n"
        content += f"当前积分: {profile['points']}\n"
        content += f"签到结果: {result.get('msg', '未知状态')}\n"
        
        if result.get('code') == 0:
            success_accounts += 1
            history_content = extract_chinese(f"{result['data']['today_history']}")
            content += f"签到历史: {history_content}\n"
        else:
            content += "签到状态: 失败\n"
        
        content += "-" * 20 + "\n"
        
        # 再次间隔
        time.sleep(generate_interval())
        logger.log(f"第 {i} 个账号处理完成", "success", i)
    
    # 汇总统计
    elapsed = logger.get_elapsed_time()
    logger.log("=" * 50)
    logger.log(f"任务完成 - 总耗时: {elapsed}秒", "info")
    
    if cookies_found:
        logger.log(f"处理账号: {total_accounts}个, 成功: {success_accounts}个", 
                  "success" if success_accounts == total_accounts else "warning")
    else:
        logger.log("未找到任何有效的cookie配置，请检查环境变量ABLESCICOOKIE", "error")
        content += "\n❌ 错误: 未找到有效的cookie配置\n"
    
    logger.log("=" * 50)
    
    # 添加日志到通知内容
    content += f"\n详细日志:\n{logger.get_log_content()}"
    content += "\n" + "=" * 26
    
    # 发送通知
    try:
        send("科研通签到", content)
        logger.log("通知发送成功", "success")
    except Exception as e:
        logger.log(f"通知发送失败: {str(e)}", "error")
    
    print(content)
