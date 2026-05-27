"""
SMC Trading Bot - Render.com Entry Point
Works regardless of where app.py is placed (root or src/)
"""
import sys
import os

# Determine project root dynamically
# If app.py is at root: __file__ = /project/app.py -> root = /project
# If app.py is in src: __file__ = /project/src/app.py -> root = /project
this_file = os.path.abspath(__file__)
this_dir = os.path.dirname(this_file)
parent_dir = os.path.dirname(this_dir)

# Check if we're inside src/ folder
if os.path.basename(this_dir) == "src":
    # We're in src/app.py - project root is parent
    project_root = parent_dir
else:
    # We're at root/app.py - project root is current dir
    project_root = this_dir

# Add project root to Python path
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# Also add src/ to path directly (in case imports need it)
src_dir = os.path.join(project_root, "src")
if os.path.exists(src_dir) and src_dir not in sys.path:
    sys.path.insert(0, src_dir)

# Also add config/ to path directly
config_dir = os.path.join(project_root, "config")
if os.path.exists(config_dir) and config_dir not in sys.path:
    sys.path.insert(0, config_dir)

print(f"[BOOT] Project root: {project_root}")
print(f"[BOOT] Python path: {sys.path[:3]}")

import asyncio
import threading
import time
from datetime import datetime
from flask import Flask, jsonify

# Try importing with multiple strategies
try:
    from src.main import SMCTradingBot
    print("[BOOT] Imported from src.main")
except ImportError as e1:
    print(f"[BOOT] src.main failed: {e1}")
    try:
        from main import SMCTradingBot
        print("[BOOT] Imported from main")
    except ImportError as e2:
        print(f"[BOOT] main failed: {e2}")
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("main", os.path.join(src_dir, "main.py"))
            main_module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(main_module)
            SMCTradingBot = main_module.SMCTradingBot
            print("[BOOT] Imported main.py directly")
        except Exception as e3:
            print(f"[BOOT] ALL IMPORTS FAILED: {e3}")
            raise

app = Flask(__name__)
bot_instance = None
bot_thread = None

@app.route('/')
def home():
    if bot_instance:
        return jsonify({
            "status": "running",
            "bot": "SMC Trading Bot",
            "scans_completed": getattr(bot_instance, 'scans_completed', 0),
            "signals_found_today": len(getattr(bot_instance, 'today_signals', [])),
            "time": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        })
    return jsonify({
        "status": "starting",
        "bot": "SMC Trading Bot",
        "time": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    })

@app.route('/health')
def health():
    return jsonify({"status": "healthy"}), 200

@app.route('/stats')
def stats():
    if bot_instance:
        return jsonify({
            "scans_completed": getattr(bot_instance, 'scans_completed', 0),
            "total_signals_found": getattr(bot_instance, 'signals_found', 0),
            "today_signals": len(getattr(bot_instance, 'today_signals', [])),
        })
    return jsonify({"error": "Bot not initialized"}), 503

def run_bot():
    global bot_instance
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    bot_instance = SMCTradingBot()
    try:
        loop.run_until_complete(bot_instance.start())
    except Exception as e:
        print(f"[BOT THREAD] Error: {e}")
        import traceback
        traceback.print_exc()
        time.sleep(10)

if __name__ == "__main__":
    print("[RENDER] Starting SMC Trading Bot...")
    bot_thread = threading.Thread(target=run_bot, daemon=True)
    bot_thread.start()
    time.sleep(2)
    port = int(os.environ.get("PORT", 10000))
    print(f"[RENDER] Web server starting on port {port}")
    app.run(host='0.0.0.0', port=port, threaded=True)
