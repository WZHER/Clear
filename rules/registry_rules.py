r"""
注册表垃圾规则（补充 Winapp2.ini 未覆盖的部分）

扫描注册表中的无效项：
- 无效文件关联 (HKCR)
- 无效卸载信息 (HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall)
- 无效启动项 (Run keys)
- 空注册表键
- 残留 COM 组件
"""

import os
import winreg
from dataclasses import dataclass, field
from typing import List, Tuple


@dataclass
class RegistryScanResult:
    """注册表扫描结果"""
    key_path: str          # 完整注册表路径
    value_name: str        # 值名称（空表示整个键）
    reason: str            # 为什么是垃圾
    risk: str = 'low'      # 风险等级: low / medium / high
    hive: str = 'HKLM'     # 注册表根键标识: HKLM / HKCU / HKCR
    junk_type: str = ''    # 垃圾类型: 'invalid_uninstall' / 'invalid_startup' / 'invalid_file_assoc'


def scan_invalid_uninstall_entries():
    r"""
    扫描无效的卸载信息
    HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall
    HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall
    HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall
    """
    results = []

    uninstall_paths = [
        (winreg.HKEY_LOCAL_MACHINE,
         r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'),
        (winreg.HKEY_LOCAL_MACHINE,
         r'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'),
        (winreg.HKEY_CURRENT_USER,
         r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'),
    ]

    for hive, path in uninstall_paths:
        hive_name = 'HKLM' if hive == winreg.HKEY_LOCAL_MACHINE else 'HKCU'
        try:
            key = winreg.OpenKey(hive, path)
            i = 0
            while True:
                try:
                    sub_key_name = winreg.EnumKey(key, i)
                    sub_path = f'{path}\\{sub_key_name}'

                    try:
                        sub_key = winreg.OpenKey(hive, sub_path)
                        try:
                            install_location, _ = winreg.QueryValueEx(sub_key, 'InstallLocation')
                            if install_location and not os.path.exists(install_location):
                                results.append(RegistryScanResult(
                                    key_path=sub_path,
                                    value_name='InstallLocation',
                                    reason=f'安装目录不存在: {install_location}',
                                    risk='medium',
                                    hive=hive_name,
                                    junk_type='invalid_uninstall',
                                ))
                        except FileNotFoundError:
                            pass  # 没有 InstallLocation 值
                        winreg.CloseKey(sub_key)
                    except FileNotFoundError:
                        pass

                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
        except FileNotFoundError:
            pass

    return results


def scan_invalid_startup_entries():
    r"""
    扫描无效的启动项
    检查 Run / RunOnce 键中指向不存在文件的条目
    """
    results = []

    startup_paths = [
        (winreg.HKEY_LOCAL_MACHINE,
         r'SOFTWARE\Microsoft\Windows\CurrentVersion\Run'),
        (winreg.HKEY_LOCAL_MACHINE,
         r'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run'),
        (winreg.HKEY_CURRENT_USER,
         r'SOFTWARE\Microsoft\Windows\CurrentVersion\Run'),
        (winreg.HKEY_LOCAL_MACHINE,
         r'SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce'),
        (winreg.HKEY_CURRENT_USER,
         r'SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce'),
    ]

    for hive, path in startup_paths:
        hive_name = 'HKLM' if hive == winreg.HKEY_LOCAL_MACHINE else 'HKCU'
        try:
            key = winreg.OpenKey(hive, path)
            i = 0
            while True:
                try:
                    name, value, _ = winreg.EnumValue(key, i)

                    # 从值中提取文件路径
                    file_path = _extract_path_from_command(value)
                    if file_path and not os.path.exists(file_path):
                        # 检查是否环境变量中的路径（如 %ProgramFiles%）
                        expanded = os.path.expandvars(file_path)
                        if not os.path.exists(expanded):
                            results.append(RegistryScanResult(
                                key_path=path,
                                value_name=name,
                                reason=f'启动程序不存在: {file_path}',
                                risk='medium',
                                hive=hive_name,
                                junk_type='invalid_startup',
                            ))

                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
        except FileNotFoundError:
            pass

    return results


def scan_invalid_file_associations():
    """
    扫描无效的文件关联
    HKEY_CLASSES_ROOT 下的应用注册
    """
    results = []

    # 扫描 HKCR\Applications 中的无效路径
    try:
        apps_path = r'Applications'
        key = winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, apps_path)
        i = 0
        while True:
            try:
                app_name = winreg.EnumKey(key, i)
                app_full = f'{apps_path}\\{app_name}\\shell\\open\\command'

                try:
                    cmd_key = winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, app_full)
                    command, _ = winreg.QueryValueEx(cmd_key, '')
                    file_path = _extract_path_from_command(command)
                    if file_path and not os.path.exists(file_path):
                        results.append(RegistryScanResult(
                            key_path=app_full,
                            value_name='(默认)',
                            reason=f'关联程序不存在: {file_path}',
                            risk='low',
                            hive='HKCR',
                            junk_type='invalid_file_assoc',
                        ))
                    winreg.CloseKey(cmd_key)
                except FileNotFoundError:
                    pass

                i += 1
                if i > 5000:  # 防止无限循环
                    break
            except OSError:
                break
        winreg.CloseKey(key)
    except FileNotFoundError:
        pass

    return results


def _extract_path_from_command(command):
    r"""
    从命令行字符串中提取可执行文件路径
    例如: "C:\Program Files\App\app.exe" /arg  ->  C:\Program Files\App\app.exe
    """
    import re

    if not command:
        return None

    # 去除前导/后缀空格
    command = command.strip()

    # 处理带引号的路径
    match = re.match(r'"([^"]+)"', command)
    if match:
        return match.group(1)

    # 不带引号的路径
    parts = command.split()
    if parts:
        return parts[0]

    return None


def scan_empty_registry_keys():
    """扫描空的注册表键"""
    results = []

    # 只扫描软件相关的路径，避免全盘扫描
    scan_paths = [
        (winreg.HKEY_CURRENT_USER, r'SOFTWARE'),
    ]

    for hive, path in scan_paths:
        _scan_empty_keys(hive, path, results, max_depth=3, current_depth=0)

    return results


def _scan_empty_keys(hive, path, results, max_depth=3, current_depth=0):
    """递归扫描空的注册表键"""
    if current_depth >= max_depth:
        return

    try:
        key = winreg.OpenKey(hive, path)
        i = 0
        while True:
            try:
                sub_name = winreg.EnumKey(key, i)
                sub_path = f'{path}\\{sub_name}'

                # 检查是否为空键
                try:
                    sub_key = winreg.OpenKey(hive, sub_path)
                    info = winreg.QueryInfoKey(sub_key)

                    if info[0] == 0 and info[1] == 0:  # 无子键、无值
                        results.append(RegistryScanResult(
                            key_path=sub_path,
                            value_name='',
                            reason='空的注册表键',
                            risk='low',
                        ))
                    elif current_depth < max_depth - 1:
                        # 继续递归
                        _scan_empty_keys(hive, sub_path, results,
                                        max_depth, current_depth + 1)

                    winreg.CloseKey(sub_key)
                except FileNotFoundError:
                    pass

                i += 1
                if i > 500:  # 每层最多扫描500个
                    break
            except OSError:
                break
        winreg.CloseKey(key)
    except (FileNotFoundError, PermissionError, OSError):
        pass


def get_all_registry_junk():
    """
    执行所有注册表垃圾扫描
    返回: List[RegistryScanResult]
    """
    all_results = []

    all_results.extend(scan_invalid_uninstall_entries())
    all_results.extend(scan_invalid_startup_entries())
    all_results.extend(scan_invalid_file_associations())
    # 空键扫描较慢，视需要开启
    # all_results.extend(scan_empty_registry_keys())

    return all_results
