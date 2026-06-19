"""
扫描引擎

整合 Winapp2.ini 规则 + 补充规则，
扫描系统中的垃圾文件和注册表项。

设计思路：
- 每条规则对应一个扫描任务
- 任务有勾选状态 (checked)
- 扫描结果包含：文件大小、文件数量、路径列表
"""

import os
import glob
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Callable, Optional

from app.utils import (
    resolve_env, get_file_size, format_size, is_protected_path
)


@dataclass
class ScanItem:
    """一个可勾选的扫描项"""
    name: str                    # 显示名称
    category: str                # 主分类
    sub_category: str            # 子分类
    checked: bool = True         # 是否勾选
    file_count: int = 0          # 文件数量
    total_size: int = 0          # 总大小（字节）
    files: list = field(default_factory=list)  # 文件路径列表
    status: str = 'pending'      # pending / scanning / done / error
    unchecked_files: set = field(default_factory=set)  # 用户取消勾选的具体文件


@dataclass 
class ScanResult:
    """扫描结果汇总"""
    system_junk: List[ScanItem] = field(default_factory=list)
    software_junk: List[ScanItem] = field(default_factory=list)
    registry_junk: List[ScanItem] = field(default_factory=list)
    shortcut_junk: List[ScanItem] = field(default_factory=list)
    usage_traces: List[ScanItem] = field(default_factory=list)

    @property
    def all_items(self):
        return (self.system_junk + self.software_junk +
                self.registry_junk + self.shortcut_junk + self.usage_traces)

    @property
    def total_size(self):
        return sum(item.total_size for item in self.all_items if item.checked)

    @property
    def total_files(self):
        return sum(item.file_count for item in self.all_items if item.checked)


class Scanner:
    """扫描引擎"""

    def __init__(self, rules_dir=None):
        self.result = ScanResult()
        self._cancel_flag = False
        self._on_progress: Optional[Callable] = None
        self._on_complete: Optional[Callable] = None
        self._registry_cache: Optional[List] = None  # 缓存注册表扫描结果，避免重复遍历

    def set_callbacks(self, on_progress=None, on_complete=None):
        """设置回调函数"""
        self._on_progress = on_progress
        self._on_complete = on_complete

    def cancel(self):
        """取消扫描"""
        self._cancel_flag = True

    def scan_all(self):
        """一键扫描所有模块"""
        self._cancel_flag = False
        self.result = ScanResult()
        self._registry_cache = None  # 重置注册表缓存

        all_tasks = list(self._build_system_tasks())
        all_tasks += list(self._build_software_tasks())
        all_tasks += list(self._build_registry_tasks())
        all_tasks += list(self._build_shortcut_tasks())
        all_tasks += list(self._build_usage_tasks())

        total = len(all_tasks)

        for idx, (category, item) in enumerate(all_tasks):
            if self._cancel_flag:
                break

            self._scan_item(item)

            # 报告进度
            if self._on_progress:
                self._on_progress(idx + 1, total, item.name)

            # 放入结果
            if category == '系统垃圾':
                self.result.system_junk.append(item)
            elif category == '软件垃圾':
                self.result.software_junk.append(item)
            elif category == '注册表垃圾':
                self.result.registry_junk.append(item)
            elif category == '快捷方式垃圾':
                self.result.shortcut_junk.append(item)
            elif category == '使用痕迹':
                self.result.usage_traces.append(item)

        if self._on_complete:
            self._on_complete(self.result)

        return self.result

    def scan_categories(self, selected_categories):
        """按选中的分类扫描"""
        self._cancel_flag = False
        self.result = ScanResult()
        self._registry_cache = None  # 重置注册表缓存

        # 分类 -> 任务生成器的映射
        task_builders = {
            '系统垃圾': self._build_system_tasks,
            '软件垃圾': self._build_software_tasks,
            '注册表垃圾': self._build_registry_tasks,
            '快捷方式垃圾': self._build_shortcut_tasks,
            '使用痕迹': self._build_usage_tasks,
        }

        all_tasks = []
        for cat in selected_categories:
            if cat in task_builders:
                all_tasks.extend(list(task_builders[cat]()))

        total = len(all_tasks)

        for idx, (category, item) in enumerate(all_tasks):
            if self._cancel_flag:
                break

            self._scan_item(item)

            if self._on_progress:
                self._on_progress(idx + 1, total, item.name)

            if category == '系统垃圾':
                self.result.system_junk.append(item)
            elif category == '软件垃圾':
                self.result.software_junk.append(item)
            elif category == '注册表垃圾':
                self.result.registry_junk.append(item)
            elif category == '快捷方式垃圾':
                self.result.shortcut_junk.append(item)
            elif category == '使用痕迹':
                self.result.usage_traces.append(item)

        if self._on_complete:
            self._on_complete(self.result)

        return self.result

    def scan_async(self):
        """异步扫描（新线程）"""
        thread = threading.Thread(target=self.scan_all, daemon=True)
        thread.start()

    def scan_categories_async(self, selected_categories):
        """异步按分类扫描"""
        thread = threading.Thread(
            target=self.scan_categories,
            args=(selected_categories,),
            daemon=True
        )
        thread.start()

    # ==================== 各模块规则构建 ====================

    def _build_system_tasks(self):
        """构建系统垃圾扫描任务"""
        from rules.system_rules import get_system_rules

        for rule in get_system_rules():
            item = ScanItem(
                name=rule.name,
                category='系统垃圾',
                sub_category=rule.sub_category,
            )
            yield ('系统垃圾', item)

    def _build_software_tasks(self):
        """构建软件垃圾扫描任务（基于 Winapp2.ini）"""
        try:
            from rules.winapp_parser import get_rules
            parser = get_rules()
            categories = parser.get_categories()

            # 收集"软件垃圾"分类下的规则
            software_rules = categories.get('软件垃圾', {})
            for sub_name, rules in software_rules.items():
                for rule in rules:
                    item = ScanItem(
                        name=rule.name,
                        category='软件垃圾',
                        sub_category=sub_name,
                    )
                    yield ('软件垃圾', item)

        except Exception as e:
            pass

    def _build_registry_tasks(self):
        """构建注册表垃圾扫描任务"""
        tasks = [
            ('无效卸载信息', '注册表垃圾', '无效安装信息'),
            ('无效启动项', '注册表垃圾', '无效启动项'),
            ('无效文件关联', '注册表垃圾', '无效文件关联'),
        ]
        for name, cat, sub in tasks:
            item = ScanItem(name=name, category=cat, sub_category=sub)
            yield (cat, item)

    def _build_shortcut_tasks(self):
        """构建快捷方式垃圾扫描任务"""
        from rules.shortcut_rules import get_shortcut_rules

        for rule in get_shortcut_rules():
            item = ScanItem(
                name=rule.name,
                category='快捷方式垃圾',
                sub_category='无效快捷方式',
            )
            yield ('快捷方式垃圾', item)

    def _build_usage_tasks(self):
        """构建使用痕迹扫描任务"""
        tasks = [
            ('最近打开的文档', '使用痕迹', '最近文档'),
            ('运行对话框历史', '使用痕迹', '运行历史'),
            ('文件资源管理器历史', '使用痕迹', '文件夹历史'),
            ('剪贴板历史', '使用痕迹', '剪贴板'),
        ]
        for name, cat, sub in tasks:
            item = ScanItem(name=name, category=cat, sub_category=sub)
            yield (cat, item)

    # ==================== 单项扫描 ====================

    def _scan_item(self, item: ScanItem):
        """扫描单个项目"""
        item.status = 'scanning'
        item.files = []
        item.file_count = 0
        item.total_size = 0

        try:
            if item.category == '系统垃圾':
                self._scan_system_item(item)
            elif item.category == '软件垃圾':
                self._scan_software_item(item)
            elif item.category == '注册表垃圾':
                self._scan_registry_item(item)
            elif item.category == '快捷方式垃圾':
                self._scan_shortcut_item(item)
            elif item.category == '使用痕迹':
                self._scan_usage_item(item)
            item.status = 'done'
        except Exception as e:
            item.status = 'error'
            print(f'扫描出错 [{item.name}]: {e}')

    def _scan_system_item(self, item: ScanItem):
        """扫描系统垃圾"""
        from rules.system_rules import get_system_rules

        for rule in get_system_rules():
            if rule.name == item.name:
                for base_path in rule.paths:
                    self._scan_path(base_path, rule.patterns,
                                   rule.is_directory, item)

    def _scan_software_item(self, item: ScanItem):
        """扫描软件垃圾（基于Winapp2.ini规则） - O(1) 字典查找"""
        try:
            from rules.winapp_parser import get_rules
            parser = get_rules()

            # O(1) 字典索引，避免每次遍历 3715 条规则
            rule = parser.get_rule_by_name(item.name)
            if rule is None:
                return

            # 检查检测条件
            if rule.detect_file:
                detect_path = resolve_env(rule.detect_file)
                if not os.path.exists(detect_path):
                    return  # 软件未安装

            # 扫描文件
            for fk in rule.file_keys:
                self._scan_file_key(fk, item)
        except Exception:
            pass

    def _scan_registry_item(self, item: ScanItem):
        """扫描注册表垃圾（合并为一次遍历，避免重复扫描）"""
        from rules.registry_rules import get_all_registry_junk

        try:
            # 缓存注册表扫描结果，避免 3 次重复遍历
            if self._registry_cache is None:
                self._registry_cache = get_all_registry_junk()
            results = self._registry_cache

            type_map = {
                '无效卸载信息': 'invalid_uninstall',
                '无效启动项': 'invalid_startup',
                '无效文件关联': 'invalid_file_assoc',
            }

            target_type = type_map.get(item.name, '')

            count = 0
            for r in results:
                if target_type and r.junk_type != target_type:
                    continue
                # 注册表路径统一为 HKCU\... 或 HKLM\... 格式
                rpath = r.key_path
                if not rpath.upper().startswith(('HKCU\\', 'HKLM\\', 'HKCR\\')):
                    hive_name = r.hive if r.hive else 'HKLM'
                    rpath = f'{hive_name}\\{rpath}'
                item.files.append(rpath)
                count += 1

            item.file_count = count
            item.total_size = 0  # 注册表项不占磁盘空间
        except Exception as e:
            print(f'注册表扫描出错: {e}')

    def _scan_shortcut_item(self, item: ScanItem):
        """扫描快捷方式垃圾"""
        from rules.shortcut_rules import get_shortcut_rules, find_broken_shortcuts

        for rule in get_shortcut_rules():
            if rule.name == item.name:
                for path in rule.paths:
                    broken = find_broken_shortcuts(path)
                    for lnk_path, target in broken:
                        item.files.append(lnk_path)
                item.file_count = len(item.files)

    def _scan_usage_item(self, item: ScanItem):
        """扫描使用痕迹"""
        userprofile = os.environ.get('USERPROFILE', '')
        appdata = os.environ.get('APPDATA', '')

        if item.name == '最近打开的文档':
            recent_dir = os.path.join(appdata, 'Microsoft', 'Windows', 'Recent')
            self._scan_path(recent_dir, ['*.lnk', '*.url'],
                           is_directory=False, item=item)

        elif item.name == '运行对话框历史':
            import winreg
            try:
                key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                    r'SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\RunMRU')
                i = 0
                base = r'SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\RunMRU'
                while True:
                    try:
                        name, value, _ = winreg.EnumValue(key, i)
                        item.files.append(f'HKCU\\{base}\\{name}')
                        i += 1
                    except OSError:
                        break
                winreg.CloseKey(key)
                item.file_count = len(item.files)
            except FileNotFoundError:
                pass

        elif item.name == '文件资源管理器历史':
            import winreg
            try:
                key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                    r'SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\TypedPaths')
                i = 0
                base = r'SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\TypedPaths'
                while True:
                    try:
                        name, value, _ = winreg.EnumValue(key, i)
                        item.files.append(f'HKCU\\{base}\\{name}')
                        i += 1
                    except OSError:
                        break
                winreg.CloseKey(key)
                item.file_count = len(item.files)
            except FileNotFoundError:
                pass

    # ==================== 辅助方法 ====================

    # 非垃圾文件后缀（可执行文件、系统文件、重要配置文件）
    # 这些文件不应该被当作垃圾清理
    _NON_GARBAGE_EXTS = {
        '.exe', '.dll', '.sys', '.drv', '.ocx', '.msi', '.msu',
        '.pdb', '.lib', '.obj', '.bin', '.dat', '.db',
        '.ini', '.cfg', '.conf', '.xml', '.json', '.dat',
        '.pak', '.wad', '.vpk', '.assets',
    }

    # 重要目录名（在递归扫描时应跳过）
    _IMPORTANT_DIRS = {
        'bin', 'binary', 'binaries',
        'plugins', 'components',
        'locales', 'localization',
        'resources', 'assets',
    }

    @staticmethod
    def _is_garbage_path(file_path):
        """判断文件是否是真正的垃圾文件"""
        path_lower = file_path.lower()

        # 检查：路径中的某个目录名是否包含缓存/临时关键词
        # 只检查目录部分，不检查文件名，防止 cache_report.txt 等正常文件被误判
        JUNK_DIR_KEYWORDS = ['cache', 'temp', 'tmp', 'caches', 'log', 'logs', 'dump']
        segments = path_lower.split(os.sep)
        dir_segments = segments[:-1] if len(segments) > 1 else []
        is_in_junk_dir = any(
            any(keyword in segment for keyword in JUNK_DIR_KEYWORDS)
            for segment in dir_segments
        )

        # 在缓存/临时目录中 → 一定是垃圾（先检查，优先级最高）
        if is_in_junk_dir:
            return True

        # 文件名包含关键垃圾标识
        garbage_names = ['-journal', 'thumbcache', 'iconcache', '.tmp', '.old',
                        '.log', '.etl', '.dmp', '.mdmp']
        if any(gn in os.path.basename(path_lower) for gn in garbage_names):
            return True

        # 检查后缀（排除可执行文件和重要配置）
        ext = os.path.splitext(path_lower)[1]
        if ext in Scanner._NON_GARBAGE_EXTS:
            return False

        # 其他情况：保守处理，标记为非垃圾
        return False

    def _scan_path(self, base_path, patterns, is_directory, item):
        """扫描路径，收集匹配的文件"""
        if not os.path.exists(base_path):
            return

        base = Path(base_path)

        for pattern in patterns:
            if is_directory:
                # 扫描目录
                search_pattern = os.path.join(str(base), pattern)
                for p in glob.glob(search_pattern, recursive=True):
                    if os.path.isdir(p) and not is_protected_path(p):
                        # 跳过重要系统目录
                        dir_name = os.path.basename(p).lower()
                        if dir_name in self._IMPORTANT_DIRS:
                            continue
                        size = get_file_size(p)
                        item.files.append(p)
                        item.file_count += 1
                        item.total_size += size
            else:
                # 扫描文件
                search_pattern = os.path.join(str(base), pattern)
                for p in glob.glob(search_pattern, recursive=False):
                    if os.path.isfile(p) and not is_protected_path(p):
                        # 使用智能过滤：排除非垃圾文件
                        if not self._is_garbage_path(p):
                            continue
                        try:
                            size = os.path.getsize(p)
                            item.files.append(p)
                            item.file_count += 1
                            item.total_size += size
                        except OSError:
                            pass

    def _scan_file_key(self, file_key, item):
        """
        解析并扫描 Winapp2.ini 的 FileKey
        格式: BasePath|Filter|Options
        """
        parts = file_key.split('|')
        if len(parts) < 2:
            return

        base_path = resolve_env(parts[0])
        filters = parts[1].split(';') if parts[1] else ['*']
        options = parts[2] if len(parts) > 2 else ''

        if not os.path.exists(base_path):
            return

        for f in filters:
            f = f.strip()
            if not f:
                continue

            if 'RECURSE' in options:
                # 递归扫描
                search_path = os.path.join(base_path, '**', f)
                for p in glob.glob(search_path, recursive=True):
                    if os.path.isfile(p) and not is_protected_path(p):
                        # 智能过滤
                        if not self._is_garbage_path(p):
                            continue
                        try:
                            size = os.path.getsize(p)
                            item.files.append(p)
                            item.file_count += 1
                            item.total_size += size
                        except OSError:
                            pass
            else:
                search_path = os.path.join(base_path, f)
                for p in glob.glob(search_path):
                    if not is_protected_path(p):
                        try:
                            if os.path.isfile(p):
                                # 智能过滤
                                if not self._is_garbage_path(p):
                                    continue
                                size = os.path.getsize(p)
                                item.files.append(p)
                                item.file_count += 1
                                item.total_size += size
                            elif os.path.isdir(p) and 'REMOVESELF' in options:
                                # 检查目录名是否符合垃圾特征
                                dir_name = os.path.basename(p).lower()
                                if dir_name in self._IMPORTANT_DIRS:
                                    continue
                                size = get_file_size(p)
                                item.files.append(p)
                                item.file_count += 1
                                item.total_size += size
                        except OSError:
                            pass
