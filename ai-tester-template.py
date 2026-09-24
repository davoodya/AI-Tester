#!/usr/bin/env python3
"""
ai-tester.py  (Upgraded)
Test OpenAI-compatible or Anthropic-compatible APIs with multi-model,
conversation, streaming, latency/token stats, auto-retry, config save/load,
models listing and logging.
"""

import argparse
import sys
import json
import time
import os
from datetime import datetime
from typing import List, Optional, Dict, Any, Tuple

# ---------- Color support ----------
try:
    from colorama import init, Fore, Style
    init(autoreset=True)
    HAS_COLOR = True
except ImportError:
    HAS_COLOR = False
    class Fore:
        GREEN = RED = YELLOW = CYAN = MAGENTA = BLUE = WHITE = RESET = ""
    class Style:
        BRIGHT = DIM = RESET_ALL = ""

DEFAULT_MESSAGE = "Reply only: OK"
CONFIG_FILE = "config.json"
LOG_FILE = "test-log.txt"
MAX_RETRIES = 3
RETRY_DELAY = 2  # seconds

# ---------- Helpers ----------
def color(text: str, c: str) -> str:
    if not HAS_COLOR:
        return text
    return f"{c}{text}{Style.RESET_ALL}"

def print_success(msg: str):
    line = f"[SUCCESS] {msg}"
    print(color(line, Fore.GREEN + Style.BRIGHT))
    log(line)

def print_error(msg: str):
    line = f"[ERROR] {msg}"
    print(color(line, Fore.RED + Style.BRIGHT))
    log(line)

def print_info(msg: str):
    line = f"[INFO] {msg}"
    print(color(line, Fore.CYAN))
    log(line)

def print_warning(msg: str):
    line = f"[WARNING] {msg}"
    print(color(line, Fore.YELLOW))
    log(line)

def print_header(msg: str):
    line = f"\n{'='*60}\n{msg}\n{'='*60}"
    print(color(line, Fore.MAGENTA + Style.BRIGHT))
    log(line)

def log(msg: str):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass

def get_input(prompt: str, default: Optional[str] = None) -> str:
    if default is not None:
        full = f"{prompt} [{default}]: "
    else:
        full = f"{prompt}: "
    try:
        value = input(color(full, Fore.CYAN)).strip()
        if not value and default is not None:
            return default
        return value
    except (EOFError, KeyboardInterrupt):
        print()
        print_error("Input cancelled by user.")
        sys.exit(1)

def normalize_type(value: str) -> str:
    value = str(value).strip().lower()
    if value in ("1", "openai", "o"):
        return "openai"
    if value in ("2", "anthropic", "a"):
        return "anthropic"
    return value

def parse_list(value: str) -> List[str]:
    """Parse comma-separated string or file path into list of non-empty items."""
    if not value:
        return []
    value = value.strip()
    # Check if it looks like a file path
    if os.path.isfile(value):
        try:
            with open(value, "r", encoding="utf-8") as f:
                items = [line.strip() for line in f if line.strip() and not line.strip().startswith("#")]
            return items
        except Exception as e:
            print_error(f"Failed to read file '{value}': {e}")
            sys.exit(1)
    # Otherwise treat as comma-separated
    return [x.strip() for x in value.split(",") if x.strip()]

# ---------- Config ----------
def save_config(data: Dict[str, Any]):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print_info(f"Settings saved to {CONFIG_FILE}")
    except Exception as e:
        print_warning(f"Could not save config: {e}")

def load_config() -> Optional[Dict[str, Any]]:
    if not os.path.isfile(CONFIG_FILE):
        return None
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print_warning(f"Could not load config: {e}")
        return None

# ---------- Core API calls with Retry ----------
def request_with_retry(method, url, headers, json_data=None, stream=False, timeout=45):
    import requests
    last_exc = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.request(
                method, url,
                headers=headers,
                json=json_data,
                stream=stream,
                timeout=timeout
            )
            # Retry on 429 or 5xx
            if resp.status_code in (429, 500, 502, 503, 504):
                print_warning(f"Attempt {attempt}/{MAX_RETRIES}: HTTP {resp.status_code} – retrying in {RETRY_DELAY}s...")
                time.sleep(RETRY_DELAY * attempt)
                continue
            return resp
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            last_exc = e
            print_warning(f"Attempt {attempt}/{MAX_RETRIES}: {type(e).__name__} – retrying in {RETRY_DELAY}s...")
            time.sleep(RETRY_DELAY * attempt)
        except Exception as e:
            raise e
    if last_exc:
        raise last_exc
    raise Exception("Max retries exceeded")

# ---------- OpenAI ----------
def openai_list_models(base_url: str, api_key: str) -> bool:
    import requests
    url = base_url.rstrip("/") + "/models"
    headers = {"Authorization": f"Bearer {api_key}"}
    print_info(f"Fetching models from: {url}")
    try:
        resp = request_with_retry("GET", url, headers, timeout=20)
        print_info(f"HTTP Status: {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            models = data.get("data", [])
            print_success(f"Found {len(models)} models")
            print_header("AVAILABLE MODELS")
            for m in models:
                mid = m.get("id", str(m))
                print(color(f"  • {mid}", Fore.GREEN))
                log(f"  • {mid}")
            return True
        else:
            print_error(f"Failed: {resp.status_code}")
            print_error(resp.text[:400])
            return False
    except Exception as e:
        print_error(f"Error listing models: {e}")
        return False

def openai_chat(base_url: str, api_key: str, model: str, messages: List[Dict], stream: bool = False) -> Tuple[bool, str, Dict]:
    """
    Returns (success, response_text, stats)
    stats = {latency_ms, prompt_tokens, completion_tokens, total_tokens}
    """
    import requests
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": 1024,
        "temperature": 0.3,
        "stream": stream,
    }
    if stream:
        payload["stream_options"] = {"include_usage": True}  # some providers support it

    start = time.perf_counter()
    try:
        resp = request_with_retry("POST", url, headers, json_data=payload, stream=stream, timeout=60)
        latency = (time.perf_counter() - start) * 1000

        if resp.status_code != 200:
            print_error(f"HTTP {resp.status_code}")
            try:
                print_error(json.dumps(resp.json(), indent=2)[:500])
            except Exception:
                print_error(resp.text[:400])
            return False, "", {}

        if stream:
            full_text = ""
            usage = {}
            print(color("\n[STREAMING RESPONSE]", Fore.CYAN + Style.BRIGHT))
            for line in resp.iter_lines(decode_unicode=True):
                if not line:
                    continue
                if line.startswith("data: "):
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                        delta = chunk.get("choices", [{}])[0].get("delta", {})
                        content = delta.get("content", "")
                        if content:
                            print(content, end="", flush=True)
                            full_text += content
                        if "usage" in chunk:
                            usage = chunk["usage"]
                    except json.JSONDecodeError:
                        continue
            print()  # newline after stream
            stats = {
                "latency_ms": round(latency, 1),
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "total_tokens": usage.get("total_tokens"),
            }
            return True, full_text.strip(), stats
        else:
            data = resp.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            usage = data.get("usage", {})
            stats = {
                "latency_ms": round(latency, 1),
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "total_tokens": usage.get("total_tokens"),
            }
            return True, content.strip(), stats

    except Exception as e:
        print_error(f"Request failed: {e}")
        return False, "", {}

# ---------- Anthropic ----------
def anthropic_list_models(base_url: str, api_key: str) -> bool:
    import requests
    # Most Anthropic-compatible endpoints use /v1/models
    url = base_url.rstrip("/") + "/v1/models"
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
    }
    print_info(f"Fetching models from: {url}")
    try:
        resp = request_with_retry("GET", url, headers, timeout=20)
        print_info(f"HTTP Status: {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            models = data.get("data", data.get("models", []))
            print_success(f"Found {len(models)} models")
            print_header("AVAILABLE MODELS")
            for m in models:
                mid = m.get("id", m.get("name", str(m)))
                print(color(f"  • {mid}", Fore.GREEN))
                log(f"  • {mid}")
            return True
        else:
            # fallback: try without /v1
            url2 = base_url.rstrip("/") + "/models"
            resp2 = request_with_retry("GET", url2, headers, timeout=15)
            if resp2.status_code == 200:
                data = resp2.json()
                models = data.get("data", data.get("models", []))
                print_success(f"Found {len(models)} models (fallback)")
                print_header("AVAILABLE MODELS")
                for m in models:
                    mid = m.get("id", m.get("name", str(m)))
                    print(color(f"  • {mid}", Fore.GREEN))
                return True
            print_error(f"Failed: {resp.status_code}")
            print_error(resp.text[:400])
            return False
    except Exception as e:
        print_error(f"Error listing models: {e}")
        return False

def anthropic_chat(base_url: str, api_key: str, model: str, messages: List[Dict], stream: bool = False) -> Tuple[bool, str, Dict]:
    import requests
    url = base_url.rstrip("/") + "/v1/messages"
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }
    # Convert OpenAI-style messages to Anthropic (system is separate, but we keep simple)
    anth_messages = []
    for m in messages:
        role = m["role"]
        if role == "system":
            continue  # skip or handle later
        anth_messages.append({"role": role, "content": m["content"]})

    payload = {
        "model": model,
        "max_tokens": 1024,
        "messages": anth_messages,
        "stream": stream,
    }

    start = time.perf_counter()
    try:
        resp = request_with_retry("POST", url, headers, json_data=payload, stream=stream, timeout=60)
        latency = (time.perf_counter() - start) * 1000

        if resp.status_code != 200:
            print_error(f"HTTP {resp.status_code}")
            try:
                print_error(json.dumps(resp.json(), indent=2)[:500])
            except Exception:
                print_error(resp.text[:400])
            return False, "", {}

        if stream:
            full_text = ""
            usage = {}
            print(color("\n[STREAMING RESPONSE]", Fore.CYAN + Style.BRIGHT))
            for line in resp.iter_lines(decode_unicode=True):
                if not line:
                    continue
                if line.startswith("data: "):
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                        if chunk.get("type") == "content_block_delta":
                            text = chunk.get("delta", {}).get("text", "")
                            if text:
                                print(text, end="", flush=True)
                                full_text += text
                        if chunk.get("type") == "message_delta":
                            usage = chunk.get("usage", usage)
                        if "usage" in chunk:
                            usage = chunk["usage"]
                    except json.JSONDecodeError:
                        continue
            print()
            stats = {
                "latency_ms": round(latency, 1),
                "prompt_tokens": usage.get("input_tokens"),
                "completion_tokens": usage.get("output_tokens"),
                "total_tokens": (usage.get("input_tokens") or 0) + (usage.get("output_tokens") or 0) or None,
            }
            return True, full_text.strip(), stats
        else:
            data = resp.json()
            content = ""
            for block in data.get("content", []):
                if block.get("type") == "text":
                    content += block.get("text", "")
            usage = data.get("usage", {})
            stats = {
                "latency_ms": round(latency, 1),
                "prompt_tokens": usage.get("input_tokens"),
                "completion_tokens": usage.get("output_tokens"),
                "total_tokens": (usage.get("input_tokens") or 0) + (usage.get("output_tokens") or 0) or None,
            }
            return True, content.strip(), stats

    except Exception as e:
        print_error(f"Request failed: {e}")
        return False, "", {}

# ---------- Display stats ----------
def print_stats(stats: Dict):
    if not stats:
        return
    print(color("\n─── Performance ───", Fore.YELLOW + Style.BRIGHT))
    print(f"  Latency      : {color(str(stats.get('latency_ms', 'N/A')) + ' ms', Fore.GREEN)}")
    pt = stats.get("prompt_tokens")
    ct = stats.get("completion_tokens")
    tt = stats.get("total_tokens")
    print(f"  Prompt tokens: {color(str(pt) if pt is not None else 'N/A', Fore.CYAN)}")
    print(f"  Completion   : {color(str(ct) if ct is not None else 'N/A', Fore.CYAN)}")
    print(f"  Total tokens : {color(str(tt) if tt is not None else 'N/A', Fore.CYAN)}")
    log(f"Latency: {stats.get('latency_ms')} ms | Tokens: {pt}/{ct}/{tt}")

# ---------- Main ----------
def show_help():
    help_text = f"""
{color('AI Tester (Upgraded) - OpenAI / Anthropic Compatible', Fore.MAGENTA + Style.BRIGHT)}

{color('Usage:', Fore.YELLOW)}
  python ai-tester.py [OPTIONS]

{color('Main Options:', Fore.YELLOW)}
  -t, --type          1/openai  or  2/anthropic
  -u, --url           Base URL
  -k, --key           API Key
  -m, --model         Model name(s) – comma separated OR path to file (one model per line)
  -M, --message       Message(s) – comma separated for multi-turn conversation
                      Default: "{DEFAULT_MESSAGE}"
  -l, --last          Load last saved settings from config.json and run
  --stream            Enable streaming response
  --models-only       Only list available models (no chat)
  -h, --help          Show this help

{color('Examples:', Fore.YELLOW)}
  python ai-tester.py
  python ai-tester.py -t 1 -u https://api.groq.com/openai/v1 -k sk-... -m llama3-8b,mixtral-8x7b
  python ai-tester.py -t openai -u https://... -k sk-... -m models.txt --stream
  python ai-tester.py -l
  python ai-tester.py --models-only -t 1 -u https://api.groq.com/openai/v1 -k sk-...
  python ai-tester.py -t 2 -u https://api.anthropic.com -k sk-ant-... -m claude-3-5-sonnet-20241022 -M "Hi,Hello again"

{color('Notes:', Fore.YELLOW)}
  • Multi-model: -m "model1,model2" or -m models.txt
  • Multi-message: -M "msg1,msg2,msg3" → sequential conversation
  • Settings are auto-saved to config.json after each successful run
  • Logs are appended to test-log.txt
  • Automatic retry on timeout / 429 / 5xx (up to {MAX_RETRIES} times)
"""
    print(help_text)
    sys.exit(0)

def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("-t", "--type", dest="api_type")
    parser.add_argument("-u", "--url", dest="base_url")
    parser.add_argument("-k", "--key", dest="api_key")
    parser.add_argument("-m", "--model", dest="model")
    parser.add_argument("-M", "--message", dest="message")
    parser.add_argument("-l", "--last", action="store_true")
    parser.add_argument("--stream", action="store_true")
    parser.add_argument("--models-only", action="store_true")
    parser.add_argument("-h", "--help", action="store_true")
    args = parser.parse_args()

    if args.help:
        show_help()

    # ----- Load last config if requested -----
    if args.last:
        cfg = load_config()
        if not cfg:
            print_error("No saved config found (config.json).")
            sys.exit(1)
        print_info("Loaded last settings from config.json")
        api_type = cfg.get("type")
        base_url = cfg.get("url")
        api_key = cfg.get("key")
        models_raw = cfg.get("model", "")
        messages_raw = cfg.get("message", DEFAULT_MESSAGE)
        stream = cfg.get("stream", False)
        models_only = False
    else:
        api_type = args.api_type
        base_url = args.base_url
        api_key = args.api_key
        models_raw = args.model
        messages_raw = args.message
        stream = args.stream
        models_only = args.models_only

    print_header("AI Tester – Upgraded Edition")

    # ----- Interactive collection -----
    if not api_type:
        print(color("\nSelect API type:", Fore.YELLOW))
        print("  1 → OpenAI Compatible")
        print("  2 → Anthropic Compatible")
        api_type = get_input("Enter choice (1 or 2)")
    api_type = normalize_type(api_type)
    if api_type not in ("openai", "anthropic"):
        print_error("Invalid type. Use 1/openai or 2/anthropic.")
        sys.exit(1)
    print_info(f"Type: {api_type}")

    if not base_url:
        base_url = get_input("Enter Base URL")
    base_url = base_url.strip().rstrip("/")
    if not base_url:
        print_error("Base URL required.")
        sys.exit(1)
    print_info(f"Base URL: {base_url}")

    if not api_key:
        api_key = get_input("Enter API Key")
    api_key = api_key.strip()
    if not api_key:
        print_error("API Key required.")
        sys.exit(1)
    print_info("API Key: ********" + (api_key[-4:] if len(api_key) > 4 else "****"))

    # ----- Models-only mode -----
    if models_only:
        print()
        if api_type == "openai":
            ok = openai_list_models(base_url, api_key)
        else:
            ok = anthropic_list_models(base_url, api_key)
        sys.exit(0 if ok else 1)

    # ----- Models -----
    if not models_raw:
        models_raw = get_input("Enter Model name(s) (comma separated or file path)")
    models = parse_list(models_raw)
    if not models:
        print_error("At least one model is required.")
        sys.exit(1)
    print_info(f"Models to test: {', '.join(models)}")

    # ----- Messages -----
    if messages_raw is None:
        messages_raw = get_input("Enter Message(s) (comma separated for multi-turn)", DEFAULT_MESSAGE)
    messages_list = parse_list(messages_raw) if messages_raw else [DEFAULT_MESSAGE]
    if not messages_list:
        messages_list = [DEFAULT_MESSAGE]

    if len(messages_list) == 1 and messages_list[0] == DEFAULT_MESSAGE:
        print_warning(f'Default message "{DEFAULT_MESSAGE}" will be used.')
        print_info("Use -M / --message to change it.")

    print_info(f"Messages ({len(messages_list)}): {messages_list}")

    # ----- Save config (always after we have values) -----
    save_config({
        "type": api_type,
        "url": base_url,
        "key": api_key,
        "model": ",".join(models),
        "message": ",".join(messages_list),
        "stream": stream,
    })

    # ----- Run tests for each model -----
    overall_success = True
    for model in models:
        print_header(f"Testing model: {model}")

        # Build conversation
        conversation: List[Dict[str, str]] = []
        model_ok = True

        for i, user_msg in enumerate(messages_list, 1):
            conversation.append({"role": "user", "content": user_msg})
            print_info(f"Turn {i}/{len(messages_list)} → User: {user_msg[:80]}{'...' if len(user_msg)>80 else ''}")

            if api_type == "openai":
                success, reply, stats = openai_chat(base_url, api_key, model, conversation, stream=stream)
            else:
                success, reply, stats = anthropic_chat(base_url, api_key, model, conversation, stream=stream)

            if not success:
                model_ok = False
                overall_success = False
                break

            # Show non-stream response
            if not stream:
                print_header("MODEL RESPONSE")
                print(color(reply, Fore.GREEN))
                log(f"Response: {reply}")

            print_stats(stats)

            # Add assistant reply to conversation for next turn
            conversation.append({"role": "assistant", "content": reply})

        if model_ok:
            print_success(f"Model [{model}] finished successfully.")
        else:
            print_error(f"Model [{model}] failed.")

    print()
    if overall_success:
        print_success("All tests completed successfully.")
    else:
        print_error("Some tests failed. Check log and parameters.")
        sys.exit(1)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
        print_warning("Interrupted by user.")
        sys.exit(130)
