Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = "D:\1\daily_stock_analysis"
sh.Run """D:\1\daily_stock_analysis\.venv\Scripts\python.exe"" main.py --webui-only", 0, False