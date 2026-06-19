"""
分析 Winapp2.ini 规则库
将所有规则按 5 大模块分类：
1. 系统垃圾
2. 常用软件垃圾
3. 注册表垃圾
4. 快捷方式垃圾
5. 使用痕迹
"""

import re
import os


def parse_winapp2(filepath):
    """解析 Winapp2.ini 文件"""
    sections = []
    current_section = None

    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            line = line.strip()

            # 跳过空行和注释
            if not line or line.startswith(';'):
                continue

            # 新节
            if line.startswith('[') and line.endswith(']'):
                if current_section:
                    sections.append(current_section)
                current_section = {
                    'name': line[1:-1],
                    'langsecref': '',
                    'section': '',
                    'detect_file': '',
                    'detect': '',
                    'file_keys': [],
                    'reg_keys': [],
                    'warning': '',
                    'default': '',
                }
                continue

            if current_section is None:
                continue

            # 解析键值对
            if '=' in line:
                key, value = line.split('=', 1)

                if key.startswith('LangSecRef'):
                    current_section['langsecref'] = value
                elif key.startswith('Section'):
                    current_section['section'] = value
                elif key.startswith('DetectFile'):
                    current_section['detect_file'] = value
                elif key.startswith('Detect'):
                    current_section['detect'] = value
                elif key.startswith('FileKey'):
                    current_section['file_keys'].append(value)
                elif key.startswith('RegKey'):
                    current_section['reg_keys'].append(value)
                elif key == 'Warning':
                    current_section['warning'] = value
                elif key == 'Default':
                    current_section['default'] = value

    if current_section:
        sections.append(current_section)

    return sections


# LangSecRef 到类别的映射
LANG_MAP = {
    '3021': '应用程序',
    '3022': '互联网',
    '3023': '多媒体',
    '3024': '实用工具',
    '3025': 'Windows系统',
    '3026': 'Firefox',
    '3029': 'Chrome浏览器',
    '3031': 'Windows商店',
}


# ========== 我们的 5 大分类规则 ==========

def classify_entry(entry):
    """
    将单条规则分类到我们的5大模块
    返回: (主分类, 子分类, 条目名称, 详情)
    """
    name = entry['name'].rstrip(' *')
    lang = entry['langsecref']
    section = entry['section']
    detect_file = entry['detect_file'].lower()
    detect = entry['detect'].lower()
    file_keys = entry['file_keys']
    reg_keys = entry['reg_keys']
    warning = entry['warning']

    # 所有文本转化为小写便于匹配
    full_text = (name + ' ' + detect_file + ' ' + detect + ' ' +
                 ' '.join(file_keys) + ' '.join(reg_keys) + ' ' +
                 section).lower()

    # ----- 分类逻辑 -----

    categories = []

    # 1. 系统垃圾：Windows 系统相关
    system_keywords = [
        'windows', 'thumbnails', 'prefetch', 'memory dump',
        'error report', 'wer', 'crash dumps', 'system',
        'temp', 'temporary', 'event logs', 'delivery optimization',
        'font cache', 'icon cache', 'dns cache',
        'windows update', 'windows defender', 'msi',
        'installer', '%windir%', '%systemroot%',
        'dump', '.dmp', 'debug', 'recycle bin',
        '通知', 'notification',
    ]
    # 排除某些包含 "temp" 但不是系统级的
    system_exclude = ['internet', 'browser', 'chrome', 'firefox', 'edge',
                       'opera', 'vivaldi', 'brave']

    is_system = False
    for kw in system_keywords:
        if kw in full_text:
            # 检查排除词
            excluded = False
            for ex in system_exclude:
                if ex in name.lower():
                    excluded = True
                    break
            if not excluded:
                is_system = True

    # 检查 LangSecRef=3025 (Windows)
    if lang == '3025':
        is_system = True

    if is_system:
        categories.append(('系统垃圾', _get_system_sub(name, full_text), name))

    # 2. 软件垃圾：第三方软件
    software_patterns = [
        # 浏览器
        'chrome', 'firefox', 'edge', 'opera', 'vivaldi', 'brave',
        'chromium', 'internet explorer', 'safari', 'maxthon',
        '360', 'qqbrowser', 'sogou', 'baidu', 'uc browser',
        # 通讯
        'wechat', '微信', 'qq', '钉钉', 'dingtalk', 'telegram',
        'discord', 'slack', 'skype', 'teams', 'zoom',
        # 办公
        'office', 'word', 'excel', 'powerpoint', 'adobe',
        'photoshop', 'illustrator', 'notepad++', 'vscode',
        'visual studio', 'eclipse', 'android studio',
        'wps', 'libreoffice',
        # 媒体
        'vlc', 'potplayer', 'mpc', 'spotify', 'itunes',
        'windows media player',
        # 压缩
        '7-zip', 'winrar', 'winzip', 'peazip',
        # 下载
        'idm', 'download manager', 'utorrent', 'qbittorrent',
        '迅雷', 'thunder',
        # 安全
        'defender', 'antivirus', 'malwarebytes', 'ccleaner',
        # 游戏平台
        'steam', 'epic', 'origin', 'ubisoft', 'gog',
        'battle.net', 'ea app',
        # 开发
        'python', 'node', 'npm', 'git', 'docker',
        'java', '.net framework', '.net platform',
        # 其他常见软件
        'dropbox', 'onedrive', 'google drive',
        'teamviewer', 'anydesk', 'logitech',
        'nvidia', 'amd', 'intel',
        'java', 'adobe',
    ]

    is_software = False
    for pattern in software_patterns:
        if pattern in full_text:
            is_software = True
            break

    if is_software and not is_system:
        categories.append(('软件垃圾', _get_software_sub(name, full_text), name))

    # 3. 注册表垃圾：包含 RegKey 的规则
    if reg_keys and not is_system and not is_software:
        categories.append(('注册表垃圾', '无效注册表项', name))
    elif reg_keys:
        # 如果已经有系统/软件分类，注册表作为附加分类
        categories.append(('注册表垃圾', _get_registry_sub(name, full_text), name))

    # 4. 快捷方式垃圾
    shortcut_keywords = ['shortcut', '.lnk', 'broken', 'invalid link',
                          'start menu', 'desktop', 'taskbar', 'jump list']
    if any(kw in full_text for kw in shortcut_keywords):
        categories.append(('快捷方式垃圾', '无效快捷方式', name))

    # 5. 使用痕迹
    trace_keywords = [
        'history', 'recent', 'last', 'mru', 'most recently used',
        'cookie', 'session', 'log', 'visited', 'typed url',
        'download history', 'browsing history', 'search history',
        'url history', 'autocomplete', 'autofill', 'form data',
        'password', 'saved', 'prefetch',
        'run dialog', 'run history',
        'clipboard', 'jumplist',
        'backup', 'bookmark', 'favicon',
    ]
    if any(kw in full_text for kw in trace_keywords):
        if not is_system or ('history' in full_text or 'recent' in full_text or
                               'cookie' in full_text or 'mru' in full_text):
            categories.append(('使用痕迹', _get_trace_sub(name, full_text), name))

    # 无法归类的放入"其他"
    if not categories:
        categories.append(('其他', '未分类', name))

    return categories


def _get_system_sub(name, full_text):
    if 'thumbnail' in full_text:
        return '缩略图缓存'
    if 'prefetch' in full_text:
        return '预读取文件'
    if 'memory dump' in full_text or 'crash' in full_text:
        return '内存转储/崩溃文件'
    if 'error report' in full_text or 'wer' in full_text:
        return '错误报告'
    if 'temp' in full_text or 'temporary' in full_text:
        return '临时文件'
    if 'event log' in full_text or 'log' in full_text:
        return '系统日志'
    if 'font cache' in full_text:
        return '字体缓存'
    if 'icon cache' in full_text:
        return '图标缓存'
    if 'dns cache' in full_text:
        return 'DNS缓存'
    if 'update' in full_text:
        return '更新缓存'
    if 'defender' in full_text:
        return 'Windows Defender'
    if 'msi' in full_text or 'installer' in full_text:
        return '安装程序缓存'
    if 'delivery optimization' in full_text:
        return '传递优化'
    if 'dump' in full_text or '.dmp' in full_text:
        return '转储文件'
    if 'recycle' in full_text:
        return '回收站'
    return '系统缓存/日志'


def _get_software_sub(name, full_text):
    if any(b in full_text for b in ['chrome', 'chromium']):
        return 'Chrome浏览器'
    if 'edge' in name.lower() and 'knowledge' not in full_text:
        return 'Edge浏览器'
    if 'firefox' in full_text:
        return 'Firefox浏览器'
    if 'opera' in full_text:
        return 'Opera浏览器'
    if '360' in full_text:
        return '360浏览器'
    if 'qq' in full_text and 'browser' not in full_text:
        return 'QQ'
    if 'wechat' in full_text or '微信' in full_text:
        return '微信'
    if 'office' in full_text:
        return 'Office'
    if 'adobe' in full_text or 'photoshop' in full_text:
        return 'Adobe系列'
    if 'vlc' in full_text:
        return 'VLC播放器'
    if 'steam' in full_text:
        return 'Steam'
    if 'java' in full_text:
        return 'Java'
    if '.net' in full_text:
        return '.NET Framework'
    if '7-zip' in full_text:
        return '7-Zip'
    if 'visual studio' in full_text:
        return 'Visual Studio'
    if 'nvidia' in full_text:
        return 'NVIDIA'
    if 'amd' in full_text:
        return 'AMD'
    if 'teamviewer' in full_text:
        return 'TeamViewer'
    if 'dropbox' in full_text:
        return 'Dropbox'
    if 'onedrive' in full_text:
        return 'OneDrive'
    return '其他软件'


def _get_registry_sub(name, full_text):
    if 'install' in full_text or 'uninstall' in full_text:
        return '无效安装/卸载信息'
    if 'startup' in full_text or 'run' in full_text:
        return '无效启动项'
    if 'file' in full_text and ('assoc' in full_text or 'extension' in full_text):
        return '无效文件关联'
    if 'com' in full_text or 'activex' in full_text:
        return '残留COM组件'
    if 'mru' in full_text or 'recent' in full_text:
        return '最近使用记录'
    return '残留注册表项'


def _get_trace_sub(name, full_text):
    if 'history' in full_text:
        return '浏览/下载历史'
    if 'cookie' in full_text:
        return 'Cookie'
    if 'session' in full_text:
        return '会话记录'
    if 'password' in full_text or 'login' in full_text:
        return '密码/登录信息'
    if 'autofill' in full_text or 'autocomplete' in full_text:
        return '自动填充数据'
    if 'mru' in full_text or 'recent' in full_text:
        return '最近使用记录'
    if 'bookmark' in full_text or 'favicon' in full_text:
        return '书签缓存'
    if 'log' in full_text:
        return '日志记录'
    return '使用痕迹'


# ========== 统计输出 ==========

def main():
    import sys
    sys.stdout.reconfigure(encoding='utf-8')

    filepath = r"c:\Users\Symbol\Desktop\Clear\Winapp2.ini"

    if not os.path.exists(filepath):
        print("[X] Winapp2.ini 文件不存在！")
        return

    print("[*] 正在解析 Winapp2.ini ...")
    sections = parse_winapp2(filepath)
    print(f"[OK] 解析完成，共 {len(sections)} 条规则\n")

    # 分类统计
    stats = {
        '系统垃圾': {},
        '软件垃圾': {},
        '注册表垃圾': {},
        '快捷方式垃圾': {},
        '使用痕迹': {},
        '其他': {},
    }

    all_results = []  # (主分类, 子分类, 名称)

    for entry in sections:
        cats = classify_entry(entry)
        for main_cat, sub_cat, name in cats:
            if main_cat not in stats:
                stats[main_cat] = {}
            if sub_cat not in stats[main_cat]:
                stats[main_cat][sub_cat] = []
            stats[main_cat][sub_cat].append(name)
            all_results.append((main_cat, sub_cat, name))

    # 输出统计
    print("=" * 70)
    print("[===] Winapp2.ini 规则库分析结果")
    print("=" * 70)

    for main_cat in ['系统垃圾', '软件垃圾', '注册表垃圾', '快捷方式垃圾', '使用痕迹', '其他']:
        sub_dict = stats.get(main_cat, {})
        total = sum(len(v) for v in sub_dict.values())
        print(f"\n{'='*70}")
        print(f"--- {main_cat} (共 {total} 项)")
        print(f"{'='*70}")
        for sub_cat, names in sorted(sub_dict.items(), key=lambda x: -len(x[1])):
            print(f"\n    [+] {sub_cat} ({len(names)} 项)")
            for n in names[:15]:  # 每类最多显示15个
                print(f"      - {n}")
            if len(names) > 15:
                print(f"      ... 还有 {len(names) - 15} 项")

    # 总体统计
    print(f"\n{'='*70}")
    print(f"[===] 总体统计")
    print(f"{'='*70}")
    print(f"  总规则数: {len(sections)}")
    for main_cat in ['系统垃圾', '软件垃圾', '注册表垃圾', '快捷方式垃圾', '使用痕迹', '其他']:
        cnt = sum(len(v) for v in stats.get(main_cat, {}).values())
        bar = '#' * (cnt // 50)
        print(f"  {main_cat:　<8s}: {cnt:>5d} 项  {bar}")


if __name__ == '__main__':
    main()
