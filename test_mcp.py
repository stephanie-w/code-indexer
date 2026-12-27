#!/usr/bin/env python3
"""Test script to interact with MCP server."""

import json
import shutil
import subprocess


def run_mcp_server() -> subprocess.Popen[str]:
    """Run the MCP server and return process."""
    uv = shutil.which("uv")
    if uv is None:
        raise RuntimeError("uv not found on PATH")
    proc = subprocess.Popen(  # noqa: S603
        [uv, "run", "code-indexer", "server"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    return proc


def send_request(proc: subprocess.Popen[str], request: dict) -> dict:
    """Send a JSON-RPC request and return response."""
    request_json = json.dumps(request) + "\n"
    if proc.stdin is None or proc.stdout is None:
        raise RuntimeError("process pipes not open")
    proc.stdin.write(request_json)
    proc.stdin.flush()

    # Read response
    response_line = proc.stdout.readline()
    return json.loads(response_line)


def main() -> None:
    proc = run_mcp_server()

    try:
        # Initialize
        init_response = send_request(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1.0"},
                },
            },
        )
        print("Initialize:", init_response)

        # List tools
        tools_response = send_request(
            proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
        )
        print("\nTools available:")
        for tool in tools_response.get("result", {}).get("tools", []):
            print(f"  - {tool['name']}: {tool['description']}")

        # List codebases
        list_response = send_request(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "list_codebases", "arguments": {}},
            },
        )
        print("\nList codebases:")
        print(list_response.get("result", {}).get("content", [{}])[0].get("text", ""))

        # Search symbols
        search_response = send_request(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "search_symbols",
                    "arguments": {"pattern": "StatusLine", "limit": 5},
                },
            },
        )
        print("\nSearch StatusLine:")
        print(search_response.get("result", {}).get("content", [{}])[0].get("text", ""))

    finally:
        if proc.stdin is not None:
            proc.stdin.close()
        proc.terminate()
        proc.wait()


if __name__ == "__main__":
    main()
