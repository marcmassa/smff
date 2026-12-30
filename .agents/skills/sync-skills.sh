#!/bin/bash
# Brings the skills of the central registry to .agents/skills/. They are instructions that agents follow, so pin the registry to a commit
# that somebody reviewed:
#   .agents/agentic.json:  "skills": {"registry": {"url": "<git url>", "ref": "<40-hex commit>"}}
#   or the environment:    SKILLS_REGISTRY_URL, SKILLS_REGISTRY_REF
[[ $0 = */* ]] && here="${0%/*}/../.." || here=../..
unset ROOT_DIR
exec "$BASH" "$here/.agents/bootstrap.sh" sync-skills "$@"
