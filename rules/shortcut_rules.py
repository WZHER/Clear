"""
快捷方式垃圾规则

扫描桌面、开始菜单、任务栏中的无效快捷方式
"""

import os
import sys
from dataclasses import dataclass, field


@dataclass
class ShortcutRule:
    """快捷方式扫描规则"""
    name: str
    paths: list = field(default_factory=list)
    description: str = ''


def get_shortcut_rules():
    """获取所有快捷方式扫描规则"""

    userprofile = os.environ.get('USERPROFILE', '')
    appdata = os.environ.get('APPDATA', '')
    windir = os.environ.get('SystemRoot', r'C:\Windows')

    rules = [
        ShortcutRule(
            name='桌面快捷方式',
            paths=[
                os.path.join(userprofile, 'Desktop'),
                os.path.join(os.environ.get('PUBLIC', ''), 'Desktop'),
            ],
            description='扫描桌面上的无效快捷方式 (.lnk)',
        ),
        ShortcutRule(
            name='开始菜单快捷方式',
            paths=[
                os.path.join(appdata, 'Microsoft', 'Windows', 'Start Menu'),
                os.path.join(os.environ.get('PROGRAMDATA', ''),
                             'Microsoft', 'Windows', 'Start Menu'),
            ],
            description='扫描开始菜单中的无效快捷方式',
        ),
        ShortcutRule(
            name='任务栏快捷方式',
            paths=[
                os.path.join(appdata, 'Microsoft', 'Internet Explorer',
                             'Quick Launch', 'User Pinned', 'TaskBar'),
            ],
            description='扫描任务栏固定但失效的快捷方式',
        ),
        ShortcutRule(
            name='最近使用快捷方式',
            paths=[
                os.path.join(appdata, 'Microsoft', 'Windows', 'Recent'),
            ],
            description='扫描最近使用中指向不存在文件的快捷方式',
        ),
    ]

    return rules


def resolve_shortcut_target(lnk_path):
    """
    解析 .lnk 文件的目标路径
    使用 Windows Shell API
    返回: 目标路径 | None(不存在) | '__UNRESOLVED__'(无法解析)
    """
    try:
        import pythoncom
        from win32com.shell import shell, shellcon

        pythoncom.CoInitialize()
        try:
            shortcut = pythoncom.CoCreateInstance(
                shell.CLSID_ShellLink,
                None,
                pythoncom.CLSCTX_INPROC_SERVER,
                shell.IID_IShellLink
            )
            persist_file = shortcut.QueryInterface(pythoncom.IID_IPersistFile)
            persist_file.Load(lnk_path)
            target_path = shortcut.GetPath(shell.SLGP_RAWPATH)
            return target_path[0] if target_path[0] else None
        finally:
            pythoncom.CoUninitialize()
    except ImportError:
        # 如果没有 win32com → 无法判断目标，返回标记值
        return '__UNRESOLVED__'
    except Exception:
        return '__UNRESOLVED__'


def _resolve_lnk_fallback(lnk_path):
    """备用方法：读取 .lnk 文件的二进制结构（简化版，不可靠）"""
    try:
        with open(lnk_path, 'rb') as f:
            f.read(0x14)
            flags = int.from_bytes(f.read(4), 'little')
            has_target = flags & 0x01
            has_link_info = flags & 0x02

            if not has_target and not has_link_info:
                return None  # 确实没有目标 → 无效

            # 有目标但无法解析 → 不确定
            return '__UNRESOLVED__'
    except Exception:
        return '__UNRESOLVED__'


def find_broken_shortcuts(directory):
    """
    扫描目录中的无效快捷方式
    只有**确认目标不存在**的才返回，无法解析的跳过
    返回: [(lnk_path, target_path), ...]
    """
    import glob
    import re
    broken = []

    if not os.path.isdir(directory):
        return broken

    for lnk_file in glob.glob(os.path.join(directory, '*.lnk'), recursive=False):
        try:
            target = resolve_shortcut_target(lnk_file)
            if target == '__UNRESOLVED__':
                # 无法解析目标 → 不确定，跳过（保守安全）
                continue
            if target is None:
                # 目标确实为空 → 无效
                broken.append((lnk_file, target))
                continue

            # 虚拟文件夹/Shell 命名空间 (::{GUID}) → 不是无效，跳过
            if re.match(r'^::\{[0-9A-Fa-f-]+\}', target):
                continue

            # 目标路径不存在 → 无效
            if not os.path.exists(target):
                broken.append((lnk_file, target))
        except Exception:
            # 出错 → 跳过，不冒险删除
            pass

    return broken
