"""
系统垃圾规则（补充 Winapp2.ini 未覆盖的部分）

这些规则是 Winapp2.ini 没有或不够完整的，
我们自己定义。
"""

import os
import glob
from dataclasses import dataclass, field


def _get_recycle_bin_paths():
    """动态获取所有存在的盘符的回收站路径"""
    import ctypes
    drives = []
    try:
        # 使用 Windows API 获取所有逻辑驱动器
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for i in range(26):
            if bitmask & (1 << i):
                drive_letter = chr(ord('A') + i)
                drive_path = f'{drive_letter}:\\'
                recycle = os.path.join(drive_path, '$Recycle.Bin')
                if os.path.exists(recycle):
                    drives.append(recycle)
    except Exception:
        # 回退：检查常见盘符
        for drive in ['C', 'D', 'E', 'F', 'G', 'H', 'I', 'J']:
            recycle = os.path.join(f'{drive}:\\', '$Recycle.Bin')
            if os.path.exists(recycle):
                drives.append(recycle)
    if not drives:
        # 至少包含 C 盘
        c_recycle = os.path.join('C:\\', '$Recycle.Bin')
        if os.path.exists(c_recycle):
            drives.append(c_recycle)
    return drives


@dataclass
class SystemRule:
    """一条系统垃圾规则"""
    name: str
    category: str          # 主分类
    sub_category: str       # 子分类
    paths: list = field(default_factory=list)      # 路径列表
    patterns: list = field(default_factory=list)    # 文件名模式
    is_directory: bool = False  # 是否扫描目录
    description: str = ''


def get_system_rules():
    """获取所有系统垃圾规则（补充规则）"""

    windir = os.environ.get('SystemRoot', r'C:\Windows')
    userprofile = os.environ.get('USERPROFILE', '')
    localappdata = os.environ.get('LOCALAPPDATA', '')
    appdata = os.environ.get('APPDATA', '')

    rules = [

        # ============ Windows 临时文件 ============
        SystemRule(
            name='Windows 临时文件夹',
            category='系统垃圾',
            sub_category='临时文件',
            paths=[os.path.join(windir, 'Temp')],
            patterns=['*'],
            is_directory=True,
            description='Windows 系统临时文件夹中的文件',
        ),
        SystemRule(
            name='用户临时文件夹',
            category='系统垃圾',
            sub_category='临时文件',
            paths=[os.environ.get('TEMP', os.path.join(windir, 'Temp'))],
            patterns=['*'],
            is_directory=True,
            description='当前用户临时文件夹中的文件',
        ),

        # ============ Windows 日志 ============
        SystemRule(
            name='Windows 日志文件',
            category='系统垃圾',
            sub_category='系统日志',
            paths=[os.path.join(windir, 'Logs')],
            patterns=['*.log', '*.old'],
            description='Windows 系统日志文件',
        ),
        SystemRule(
            name='Windows CBS 日志',
            category='系统垃圾',
            sub_category='系统日志',
            paths=[os.path.join(windir, 'Logs', 'CBS')],
            patterns=['*.log', '*.persist'],
            description='Windows 组件服务日志',
        ),
        SystemRule(
            name='Windows DISM 日志',
            category='系统垃圾',
            sub_category='系统日志',
            paths=[os.path.join(windir, 'Logs', 'DISM')],
            patterns=['*.log'],
            description='Windows 部署映像服务日志',
        ),

        # ============ 内存转储 ============
        SystemRule(
            name='系统内存转储文件',
            category='系统垃圾',
            sub_category='内存转储',
            paths=[windir],
            patterns=['MEMORY.DMP', '*.dmp'],
            description='系统崩溃内存转储文件',
        ),
        SystemRule(
            name='小内存转储',
            category='系统垃圾',
            sub_category='内存转储',
            paths=[os.path.join(windir, 'Minidump')],
            patterns=['*.dmp'],
            description='系统小内存转储文件',
        ),

        # ============ 更新缓存 ============
        SystemRule(
            name='Windows 更新下载缓存',
            category='系统垃圾',
            sub_category='更新缓存',
            paths=[os.path.join(windir, 'SoftwareDistribution', 'Download')],
            patterns=['*'],
            is_directory=True,
            description='Windows Update 下载的更新文件',
        ),

        # ============ 缩略图 ============
        SystemRule(
            name='缩略图缓存',
            category='系统垃圾',
            sub_category='缩略图缓存',
            paths=[os.path.join(localappdata, 'Microsoft', 'Windows', 'Explorer')],
            patterns=['thumbcache_*.db', '*.db'],
            description='文件资源管理器缩略图缓存',
        ),

        # ============ 图标缓存 ============
        SystemRule(
            name='图标缓存',
            category='系统垃圾',
            sub_category='缩略图缓存',
            paths=[os.path.join(localappdata)],
            patterns=['IconCache.db', 'iconcache_*.db'],
            description='Windows 图标缓存文件',
        ),

        # ============ 字体缓存 ============
        SystemRule(
            name='字体缓存',
            category='系统垃圾',
            sub_category='系统缓存',
            paths=[os.path.join(windir, 'ServiceProfiles', 'LocalService', 'AppData', 'Local')],
            patterns=['*FontCache*', '*fontcache*'],
            description='Windows 字体缓存',
        ),

        # ============ 预读取 ============
        SystemRule(
            name='预读取文件',
            category='系统垃圾',
            sub_category='系统缓存',
            paths=[os.path.join(windir, 'Prefetch')],
            patterns=['*.pf'],
            description='Windows 预读取缓存文件',
        ),

        # ============ 错误报告 ============
        SystemRule(
            name='Windows 错误报告',
            category='系统垃圾',
            sub_category='错误报告',
            paths=[
                os.path.join(windir, 'LiveKernelReports'),
                os.path.join(appdata, 'Microsoft', 'Windows', 'WER'),
                os.path.join(localappdata, 'Microsoft', 'Windows', 'WER'),
            ],
            patterns=['*'],
            is_directory=True,
            description='Windows 错误报告文件',
        ),

        # ============ 回收站 ============
        SystemRule(
            name='回收站',
            category='系统垃圾',
            sub_category='回收站',
            paths=_get_recycle_bin_paths(),
            patterns=['*'],
            is_directory=True,
            description='所有磁盘的回收站',
        ),

        # ============ 传递优化 ============
        SystemRule(
            name='Windows 传递优化缓存',
            category='系统垃圾',
            sub_category='系统缓存',
            paths=[os.path.join(windir, 'ServiceProfiles', 'NetworkService', 'AppData', 'Local', 'Microsoft', 'Windows', 'DeliveryOptimization')],
            patterns=['*'],
            is_directory=True,
            description='Windows 更新共享缓存',
        ),
    ]

    return rules
