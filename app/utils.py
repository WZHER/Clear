"""
工具函数模块
- 环境变量解析（%TEMP%, %AppData% 等）
- 文件大小格式化
- 路径安全校验
"""

import os
import re
import ctypes
from pathlib import Path


# Windows 环境变量映射
ENV_MAP = {
    '%AppData%': os.environ.get('APPDATA', ''),
    '%LocalAppData%': os.environ.get('LOCALAPPDATA', ''),
    '%ProgramData%': os.environ.get('PROGRAMDATA', ''),
    '%ProgramFiles%': os.environ.get('ProgramFiles', ''),
    '%ProgramFiles(x86)%': os.environ.get('ProgramFiles(x86)', ''),
    '%CommonProgramFiles%': os.environ.get('CommonProgramFiles', ''),
    '%WinDir%': os.environ.get('SystemRoot', r'C:\Windows'),
    '%SystemRoot%': os.environ.get('SystemRoot', r'C:\Windows'),
    '%SystemDrive%': os.environ.get('SystemDrive', 'C:'),
    '%HomeDrive%': os.environ.get('HOMEDRIVE', 'C:'),
    '%HomePath%': os.environ.get('HOMEPATH', ''),
    '%UserProfile%': os.environ.get('USERPROFILE', ''),
    '%Temp%': os.environ.get('TEMP', ''),
    '%Tmp%': os.environ.get('TMP', ''),
    '%Public%': os.environ.get('PUBLIC', ''),
    '%AllUsersProfile%': os.environ.get('ALLUSERSPROFILE', ''),
    '%Documents%': os.path.join(os.environ.get('USERPROFILE', ''), 'Documents'),
    '%Pictures%': os.path.join(os.environ.get('USERPROFILE', ''), 'Pictures'),
    '%Music%': os.path.join(os.environ.get('USERPROFILE', ''), 'Music'),
    '%Video%': os.path.join(os.environ.get('USERPROFILE', ''), 'Videos'),
    '%Desktop%': os.path.join(os.environ.get('USERPROFILE', ''), 'Desktop'),
}


def resolve_env(path_str):
    """将路径中的环境变量替换为实际路径"""
    result = path_str
    # 先处理带百分号的
    for var, value in ENV_MAP.items():
        result = result.replace(var, value)
    # 处理 %xxx% 格式的未知变量
    result = re.sub(r'%([^%]+)%', lambda m: os.environ.get(m.group(1), m.group(0)), result)
    return result


def format_size(size_bytes):
    """格式化文件大小"""
    if size_bytes is None or size_bytes < 0:
        return '0 B'
    if size_bytes == 0:
        return '0 B'
    units = ['B', 'KB', 'MB', 'GB', 'TB']
    i = 0
    size = float(size_bytes)
    while size >= 1024 and i < len(units) - 1:
        size /= 1024
        i += 1
    return f'{size:.1f} {units[i]}' if i > 0 else f'{int(size)} B'


def get_file_size(path):
    """获取文件或目录大小"""
    path = Path(path)
    if not path.exists():
        return 0
    if path.is_file():
        try:
            return path.stat().st_size
        except OSError:
            return 0
    # 目录：递归计算
    total = 0
    try:
        for item in path.rglob('*'):
            if item.is_file():
                try:
                    total += item.stat().st_size
                except OSError:
                    pass
    except (PermissionError, OSError):
        pass
    return total


def is_admin():
    """检查是否以管理员权限运行"""
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        return False


def safe_delete(path):
    """
    安全删除文件或目录
    返回: (success: bool, error_msg: str)
    """
    try:
        p = Path(path)
        if not p.exists():
            return True, ''
        if p.is_file():
            p.unlink()
        elif p.is_dir():
            import shutil
            shutil.rmtree(p, ignore_errors=True)
        return True, ''
    except PermissionError:
        return False, '权限不足，请以管理员身份运行'
    except Exception as e:
        return False, str(e)


# 系统关键目录白名单（绝对不能删除）
PROTECTED_PATHS = [
    r'C:\Windows',
    r'C:\Windows\System32',
    r'C:\Windows\SysWOW64',
    r'C:\Windows\Boot',
    r'C:\Windows\Fonts',
    r'C:\Windows\INF',
    r'C:\Windows\Resources',
    r'C:\Windows\System',
    r'C:\Windows\WinSxS',
    r'C:\Program Files',
    r'C:\Program Files (x86)',
    r'C:\Users\*\NTUSER.DAT',
    r'C:\Users\*\AppData\Roaming\Microsoft',
    r'C:\Users\*\AppData\Local\Microsoft',
    r'C:\$Recycle.Bin',
    r'C:\System Volume Information',
    r'C:\Boot',
    r'C:\Recovery',
]


# 白名单中允许清理的子目录（在受保护路径下但安全可清理）
_ALLOWED_SUBDIRS = {
    r'c:\windows\temp',
    r'c:\windows\logs',
    r'c:\windows\prefetch',
    r'c:\windows\softwaredistribution',
    r'c:\windows\minidump',
    r'c:\windows\livekernelreports',
    r'c:\windows\memory.dmp',
}


def is_protected_path(path):
    """检查路径是否在白名单中（精确匹配 + 子目录白名单排除）"""
    path_lower = str(path).lower().rstrip('\\')
    for protected in PROTECTED_PATHS:
        protected_lower = protected.lower().rstrip('\\')
        # 支持通配符匹配模式
        pattern = re.escape(protected_lower).replace(r'\*', '.*')

        if re.match(pattern, path_lower):
            # 检查是否属于允许清理的子目录
            for allowed in _ALLOWED_SUBDIRS:
                if path_lower.startswith(allowed):
                    return False  # 允许清理
            # 精确匹配白名单项本身时保护，但子目录需额外判断
            if path_lower == protected_lower:
                return True
            # 子目录：只有当不在允许清理列表中时才保护
            if path_lower.startswith(protected_lower + '\\'):
                return True
            return True
    return False
