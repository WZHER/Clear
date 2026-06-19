"""
Clear - Windows 清理工具
基于 Winapp2.ini 社区标准的系统垃圾清理工具
"""

if __name__ == '__main__':
    from app.gui import ClearApp

    app = ClearApp()
    app.run()
