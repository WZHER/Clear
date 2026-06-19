"""
清理执行器

负责执行实际的清理操作：
- 删除文件
- 清空回收站
- 删除注册表项
"""

import os
import shutil
import threading
from dataclasses import dataclass, field
from typing import List, Callable, Optional

from app.utils import safe_delete, is_admin


@dataclass
class CleanReport:
    """清理报告"""
    total_items: int = 0
    success_count: int = 0
    fail_count: int = 0
    freed_space: int = 0     # 释放空间（字节）
    errors: list = field(default_factory=list)


class Cleaner:
    """清理执行器"""

    def __init__(self):
        self.report = CleanReport()
        self._cancel_flag = False
        self._on_progress: Optional[Callable] = None
        self._on_complete: Optional[Callable] = None

    def set_callbacks(self, on_progress=None, on_complete=None):
        self._on_progress = on_progress
        self._on_complete = on_complete

    def cancel(self):
        self._cancel_flag = True

    def clean(self, scan_result, checked_items=None):
        """
        执行清理
        scan_result: ScanResult 对象
        checked_items: 只清理勾选的项（None表示全部清理）
        """
        self._cancel_flag = False
        self.report = CleanReport()

        all_items = scan_result.all_items

        # 过滤只清理勾选的
        if checked_items is not None:
            all_items = [item for item in all_items if item.name in checked_items]
        else:
            all_items = [item for item in all_items if item.checked]

        total = len(all_items)

        for idx, item in enumerate(all_items):
            if self._cancel_flag:
                break

            if self._on_progress:
                self._on_progress(idx + 1, total, item.name)

            self._clean_item(item)

        if self._on_complete:
            self._on_complete(self.report)

        return self.report

    def clean_async(self, scan_result, checked_items=None):
        """异步清理"""
        thread = threading.Thread(
            target=self.clean,
            args=(scan_result, checked_items),
            daemon=True
        )
        thread.start()
        return thread

    def _clean_item(self, item):
        """清理单个项目"""
        if item.category == '注册表垃圾':
            self._clean_registry(item)
        else:
            self._clean_files(item)

    def _clean_files(self, item):
        """清理文件"""
        for file_path in item.files:
            if self._cancel_flag:
                break

            success, error = safe_delete(file_path)
            self.report.total_items += 1

            if success:
                self.report.success_count += 1
                # 估算释放的空间（可能不准确，因为大小在扫描时记录）
            else:
                self.report.fail_count += 1
                self.report.errors.append(f'{file_path}: {error}')

    def _delete_registry_key(self, hive, subpath):
        """递归删除注册表键（含子键），避免因子键存在而删除失败"""
        import winreg
        try:
            key = winreg.OpenKey(hive, subpath)
        except FileNotFoundError:
            return True  # 键已不存在

        # 先递归删除所有子键
        i = 0
        while True:
            try:
                sub_name = winreg.EnumKey(key, i)
                self._delete_registry_key(hive, f'{subpath}\\{sub_name}')
            except OSError:
                break
            i += 1

        # 关闭句柄后才能安全删除
        winreg.CloseKey(key)
        try:
            winreg.DeleteKey(hive, subpath)
        except Exception:
            pass
        return True

    def _delete_registry_value(self, hive, subpath, value_name):
        """删除注册表值"""
        import winreg
        try:
            key = winreg.OpenKey(hive, subpath, 0, winreg.KEY_SET_VALUE)
            winreg.DeleteValue(key, value_name)
            winreg.CloseKey(key)
            return True
        except Exception:
            return False

    def _clean_registry(self, item):
        """清理注册表项（支持键和值的删除）"""
        import winreg

        for key_path in item.files:
            if self._cancel_flag:
                break

            try:
                # 解析注册表路径
                # 格式: HKCU\path\to\key 或 HKCU\path\to\key\value_name
                path_upper = key_path.upper()
                if path_upper.startswith('HKCU\\'):
                    hive = winreg.HKEY_CURRENT_USER
                    subpath = key_path[5:]
                elif path_upper.startswith('HKLM\\'):
                    hive = winreg.HKEY_LOCAL_MACHINE
                    subpath = key_path[5:]
                elif path_upper.startswith('HKCR\\'):
                    hive = winreg.HKEY_CLASSES_ROOT
                    subpath = key_path[5:]
                else:
                    continue

                # 先尝试作为键删除
                if self._delete_registry_key(hive, subpath):
                    self.report.success_count += 1
                else:
                    # 作为值删除：分离父键路径和值名
                    if '\\' in subpath:
                        parent = '\\'.join(subpath.split('\\')[:-1])
                        vname = subpath.split('\\')[-1]
                        if self._delete_registry_value(hive, parent, vname):
                            self.report.success_count += 1
                        else:
                            self.report.fail_count += 1
                            self.report.errors.append(f'{key_path}: 无法删除')
                    else:
                        self.report.fail_count += 1
                        self.report.errors.append(f'{key_path}: 无法删除')
            except Exception as e:
                self.report.fail_count += 1
                self.report.errors.append(f'{key_path}: {e}')

            self.report.total_items += 1

    def empty_recycle_bin(self):
        """清空回收站"""
        try:
            import ctypes
            from ctypes import wintypes

            SHEmptyRecycleBin = ctypes.windll.shell32.SHEmptyRecycleBinW
            SHEmptyRecycleBin.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.DWORD]
            SHEmptyRecycleBin.restype = wintypes.HRESULT

            # SHERB_NOCONFIRMATION = 0x00000001
            # SHERB_NOPROGRESSUI = 0x00000002
            # SHERB_NOSOUND = 0x00000004
            result = SHEmptyRecycleBin(None, None, 0x00000001 | 0x00000002 | 0x00000004)
            return result == 0
        except Exception as e:
            print(f'清空回收站出错: {e}')
            return False
