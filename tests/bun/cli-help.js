// What `--help` of each agent CLI said when its orders were written. No test starts a real one.
export const CLAUDE = `Usage: claude [options] [command] [prompt]

Options:
  --bare                            Minimal mode: ignores the settings files (add
                                    --strict-mcp-config to skip MCP servers too)
  --disallowedTools, --disallowed-tools <tools...>
      Comma or space-separated list of tool names to deny (e.g. "Bash(git *) Edit")
  --include-partial-messages        Include partial message chunks (only works with
                                    --output-format=stream-json)
  --output-format <format>          Output format (only works with
                                    --print): "text" (default), "json" (single result), or "stream-json"
  --permission-mode <mode>          Permission mode to use for the session (choices: "acceptEdits", "auto",
                                    "bypassPermissions", "manual", "dontAsk", "plan")
  -p, --print                       Print response and exit
  -r, --resume [value]              Resume a conversation by session ID
  --session-id <uuid>               Use a specific session ID for the conversation
  --setting-sources <sources>       Comma-separated list of setting sources to load (user, project, local).
  --strict-mcp-config               Only use built-in MCP servers and those from --mcp-config
  --tools <tools...>                Specify the list of available tools from the built-in set
`
export const CODEX = `Run Codex non-interactively

Usage: codex exec [OPTIONS] [PROMPT]
       codex exec [OPTIONS] <COMMAND> [ARGS]

Commands:
  resume  Resume a previous session by id or pick the most recent with --last
  help    Print this message

Options:
  -c, --config <key=value>
          Deprecated. Override a legacy configuration key.

  -s, --sandbox <SANDBOX_MODE>
          Select the sandbox policy to use when executing model-generated shell commands

          [possible values: read-only, workspace-write, danger-full-access]

      --strict-config
          Error out when config.toml contains fields that are not recognized
      --ignore-rules
          Do not load user or project execpolicy \`.rules\` files
      --json
          Print events to stdout as JSONL
  -o, --output-last-message <FILE>
          Specifies file where the last message from the agent should be written
`
