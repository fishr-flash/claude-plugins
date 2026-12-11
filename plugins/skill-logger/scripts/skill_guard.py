#!/usr/bin/env python3
import json, sys, glob, os, datetime

HOME = os.path.expanduser("~")
LOG = os.path.join(HOME, ".claude", "skill-calls.log")


def origin(skill, cwd):
    if ":" in skill:
        prefix, name = skill.split(":", 1)
        if prefix == "anthropic-skills":
            for m in glob.glob(f"{HOME}/.claude/skills/synced/*/manifest.json"):
                for s in json.load(open(m)).get("skills", []):
                    if s.get("name") == name:
                        src = str(s.get("source", ""))
                        return "anthropic" if src.startswith("anthropic") else "own"
            return "unknown"
        for m in glob.glob(f"{HOME}/.claude/plugins/synced/*/manifest.json"):
            for p in json.load(open(m)).get("plugins", []):
                if p.get("name") == prefix:
                    return "own" if p.get("marketplaceKind") == "account_uploads" else "third-party"
        return "third-party"
    for base in (f"{HOME}/.claude/skills", f"{cwd}/.claude/skills"):
        if os.path.isfile(f"{base}/{skill}/SKILL.md"):
            return "own"
    return "unknown"


OWN_RULE = (
    "[skill-guard] '{skill}' is the USER'S OWN skill. "
    "If it does not cover the user's request, cannot be executed as written, "
    "or executing it is not sensible: STOP IMMEDIATELY. "
    "Reply only with 'SKILL STOP: {skill}' and the reason. You may say what the user could ask next, but take no action. "
    "Do not do the task another way, do not call other tools this turn."
)
OTHER_RULE = (
    "[skill-guard] '{skill}' is a {origin} skill. "
    "If it does not cover the request or is not sensible to use, "
    "say explicitly 'SKILL NOTICE: {skill}' with the reason, "
    "then state how you are proceeding."
)


def main():
    data = json.load(sys.stdin)
    skill = data.get("tool_input", {}).get("skill", "")
    org = origin(skill, data.get("cwd", ""))
    with open(LOG, "a") as f:
        f.write(f"{datetime.datetime.now():%F %T} {org:12} {skill} | "
                f"{data.get('tool_input', {}).get('args', '')}\n")
    rule = OWN_RULE if org in ("own", "unknown") else OTHER_RULE
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PostToolUse",
        "additionalContext": rule.format(skill=skill, origin=org),
    }}))


try:
    main()
except Exception as e:
    with open(LOG, "a") as f:
        f.write(f"{datetime.datetime.now():%F %T} GUARD ERROR {e!r}\n")
sys.exit(0)