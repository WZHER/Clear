"""
Winapp2.ini 规则解析器

解析 CCleaner 兼容的 Winapp2.ini 格式，
提取每条规则的：
- 名称、分类
- 检测条件（DetectFile / Detect）
- 要清理的文件路径（FileKey）
- 要清理的注册表项（RegKey）
"""

import os
import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class CleanRule:
    """一条清理规则"""
    name: str                          # 规则名称
    langsecref: str = ''               # CCleaner 分类ID
    section: str = ''                  # 自定义分类
    detect_file: str = ''              # 检测文件（存在才启用）
    detect: str = ''                   # 检测注册表（存在才启用）
    file_keys: list = field(default_factory=list)   # 文件清理路径
    reg_keys: list = field(default_factory=list)    # 注册表清理路径
    warning: str = ''                  # 警告信息
    default_checked: bool = False      # 是否默认勾选

    # 我们自己的分类标记
    category: str = ''                 # 主分类（系统垃圾/软件垃圾/...）
    sub_category: str = ''             # 子分类


class WinappParser:
    """Winapp2.ini 文件解析器"""

    # LangSecRef 到我们分类的映射
    LANG_CATEGORY_MAP = {
        '3021': ('软件垃圾', '应用程序'),
        '3022': ('软件垃圾', '互联网'),
        '3023': ('软件垃圾', '多媒体'),
        '3024': ('软件垃圾', '实用工具'),
        '3025': ('系统垃圾', 'Windows系统'),
        '3026': ('软件垃圾', 'Firefox'),
        '3029': ('软件垃圾', 'Chrome浏览器'),
        '3031': ('软件垃圾', 'Windows商店应用'),
    }

    # 需要显示为"使用痕迹"子分类的模式
    TRACE_PATTERNS = [
        'history', 'cookie', 'session', 'autofill',
        'autocomplete', 'password', 'login', 'mru',
        'recent', 'download', 'visited', 'typed',
        'form data', 'saved', 'bookmark',
    ]

    def __init__(self, filepath):
        self.filepath = filepath
        self.rules: list[CleanRule] = []
        self._rule_index: dict = {}  # name → rule O(1) 查找

    def parse(self):
        """解析整个文件"""
        if not os.path.exists(self.filepath):
            raise FileNotFoundError(f'规则文件不存在: {self.filepath}')

        with open(self.filepath, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()

        # 按节分割
        sections = re.split(r'\n(?=\[)', content)

        for section_text in sections:
            rule = self._parse_section(section_text)
            if rule:
                self.rules.append(rule)

        # 构建 O(1) 名称索引
        self._rule_index = {r.name: r for r in self.rules}

        return self.rules

    def _parse_section(self, text):
        """解析一个节"""
        lines = text.strip().split('\n')
        if not lines:
            return None

        # 第一行应该是节标题
        header = lines[0].strip()
        if not header.startswith('[') or not header.endswith(']'):
            return None

        name = header[1:-1].rstrip(' *')
        rule = CleanRule(name=name)

        for line in lines[1:]:
            line = line.strip()
            if not line or line.startswith(';'):
                continue

            if '=' not in line:
                continue

            key, value = line.split('=', 1)

            if key.startswith('LangSecRef'):
                rule.langsecref = value
            elif key.startswith('Section'):
                rule.section = value
            elif key.startswith('DetectFile'):
                rule.detect_file = value
            elif key.startswith('Detect'):
                rule.detect = value
            elif key.startswith('FileKey'):
                rule.file_keys.append(value)
            elif key.startswith('RegKey'):
                rule.reg_keys.append(value)
            elif key == 'Warning':
                rule.warning = value
            elif key == 'Default' and value.lower() == 'true':
                rule.default_checked = True

        # 自动分类
        self._classify(rule)
        return rule

    def _classify(self, rule):
        """根据规则内容自动分类到我们的 5 大模块"""
        full_text = (
            rule.name.lower() + ' ' +
            rule.detect_file.lower() + ' ' +
            ' '.join(rule.file_keys).lower() + ' ' +
            ' '.join(rule.reg_keys).lower()
        )

        # 按 LangSecRef 默认分类
        if rule.langsecref in self.LANG_CATEGORY_MAP:
            rule.category, rule.sub_category = self.LANG_CATEGORY_MAP[rule.langsecref]
        elif rule.section:
            rule.category = '软件垃圾'
            rule.sub_category = rule.section
        else:
            rule.category = '其他'
            rule.sub_category = '未分类'

        # 检测是否为"使用痕迹" — 只调整子分类，不改变主分类
        # 因为 Scanner 按主分类路由，改了主分类会导致规则被忽略
        if any(pattern in full_text for pattern in self.TRACE_PATTERNS):
            trace_sub = self._trace_sub_category(full_text)
            # 如果原来的子分类是通用类别，替换为更具体的使用痕迹子分类
            if rule.sub_category in ('应用程序', '互联网', '多媒体', '实用工具',
                                      'Windows系统', 'Firefox', 'Chrome浏览器',
                                      'Windows商店应用', '其他'):
                rule.sub_category = trace_sub

        # 如果含有 RegKey 但没有 FileKey，标记为注册表相关子分类
        if rule.reg_keys and not rule.file_keys:
            rule.sub_category = f'{rule.sub_category} (含注册表)'

    def _trace_sub_category(self, text):
        if 'history' in text:
            return '浏览历史'
        if 'cookie' in text:
            return 'Cookie'
        if 'session' in text:
            return '会话记录'
        if 'password' in text or 'login' in text:
            return '密码/登录信息'
        if 'autofill' in text or 'autocomplete' in text:
            return '自动填充'
        return '使用痕迹'

    def get_by_category(self, category):
        """按主分类获取规则"""
        return [r for r in self.rules if r.category == category]

    def get_by_sub_category(self, sub_category):
        """按子分类获取规则"""
        return [r for r in self.rules if r.sub_category == sub_category]

    def get_rule_by_name(self, name):
        """O(1) 按名称查找规则"""
        return self._rule_index.get(name)

    def get_categories(self):
        """获取所有主分类及子分类的统计"""
        result = {}
        for rule in self.rules:
            if rule.category not in result:
                result[rule.category] = {}
            sub = rule.sub_category or '其他'
            if sub not in result[rule.category]:
                result[rule.category][sub] = []
            result[rule.category][sub].append(rule)
        return result


# ———— 规则库单例 ————

_instance = None


def get_rules(filepath=None):
    """获取规则库（单例）"""
    global _instance
    if _instance is None:
        if filepath is None:
            # PyInstaller 打包后使用 sys._MEIPASS，开发时使用 __file__
            import sys
            if getattr(sys, 'frozen', False):
                base_dir = sys._MEIPASS
            else:
                base_dir = os.path.dirname(os.path.dirname(__file__))
            filepath = os.path.join(base_dir, 'data', 'Winapp2.ini')
        _instance = WinappParser(filepath)
        _instance.parse()
    return _instance
