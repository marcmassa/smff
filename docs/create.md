# Create a project

In the panel, opened from your copy of SMFF: Projects, "Create a project". Say its name, its place and what you want to build. You confirm each step.

| Step | What is done | Spends |
|---|---|---|
| Folder | It is made, with SMFF and Git, and enters your list | No |
| Page | An agent writes `PROJECT.md` | One order |
| You agree | You read it, and your name and the date are written in it | One order for each change you ask for |
| The rest | The agent writes `README.md`, `DESIGN.md`, the rules and the first features | One order |
| Check | SMFF is set up and checked in a copy, and then put in the project | No |

An order spends the quota of your account (`docs/orders.md`). Nothing is committed: the end gives you the command.

**To undo it**, take it off the list and delete the folder.

**Places.** You are warned if iCloud copies the folder or it is on a network disk. Dropbox, OneDrive and others are not
known: choose a folder that they do not copy.

## When it stops

Open it again in Projects: it goes on from what its files say, and repeats no finished step.

- **An order failed:** what it wrote stays. Ask again.
- **The check failed:** the project is as it was. Correct what it says and repeat.
- **The page changed after you agreed:** read it and agree again.
- **Something unexpected:** each one is named, with what to do, and nothing begins. `--mend` puts back the files of
  SMFF, and keeps what was there in `.git/smff/mended/`. If you updated SMFF since, neither it nor the check goes on: go on with your own
  agent, or create the project again in another folder.

**"Go on with my own agent"** gives a text for any agent, which does the rest. The panel then sends no order and checks nothing: run
`./check.sh`. It cannot be undone. Codex cannot write in `.agents/`: run yourself the `init` that it gives you.

## In a terminal

In your copy of SMFF, with whole paths:

```sh
P="$HOME/shop"
./.agents/bootstrap.sh create --look="$P"    # does it serve? `why` null: yes
echo "A shop for my street" | ./.agents/bootstrap.sh create --folder="$P"
./.agents/bootstrap.sh create --step="$P"    # step, page, digest, order
./.agents/bootstrap.sh create --step="$P" --order |    # only the text of the order
  ./.agents/bootstrap.sh order --cli=claude --may=write --minutes=20 --folder="$P"
./.agents/bootstrap.sh create --agree="$P" --digest="<digest>" --by="Your name"
```

Send the order again for the rest, then:

```sh
./.agents/bootstrap.sh create --finish="$P" --clis=claude-code,codex
```
