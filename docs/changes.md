# What waits to enter the main line

An agent, or you, finished some work. `changes` shows what it has, saves it and gives you the next command to copy. It joins nothing by
itself, asks no server and deletes nothing of yours.

- **Main line**: the branch with the finished work, often `main`.
- **Change**: what the main line lacks: a branch of here, one of the server, or files that nobody saved in a folder of the project.
- **Saved**: in a commit of Git. A file that is only on the disk is not saved.

```sh
./.agents/bootstrap.sh changes                                 # all that waits
./.agents/bootstrap.sh changes <name>                          # one change, and what comes NEXT
./.agents/bootstrap.sh changes <name> --diff                   # what it changes, whole, and how to save it
./.agents/bootstrap.sh changes <name> --diff --file=<path>     # only one file
echo '<message>' | ./.agents/bootstrap.sh changes <name> --save=<tree>     # save it: copy this line from --diff
echo '<text>' | ./.agents/bootstrap.sh changes <name> --say                # a remark about all of it
echo '<text>' | ./.agents/bootstrap.sh changes <name> --say --file=<path> --line=<number>
./.agents/bootstrap.sh changes <name> --ask                    # the open remarks, to give to an agent
./.agents/bootstrap.sh changes <name> --solve=<remark>         # one is solved
```

For `feat/total`, `total` is enough. For a name that begins with `-`, write `--change=<name>`.
In a text between `'`, do not write another `'`.

If it says `No program was run: this version is not built here`, the program is missing. Run the line `./rs/build.sh …` that it prints
in your copy of SMFF. It needs Rust ([more](framework-overview.md#commands-in-rust)).

## From the work to the main line

1. **Look.** `changes`, then `changes <name>`, then `--diff`.
2. **Ask for corrections**, if it needs any: `--say`, and give an agent what `--ask` prints.
3. **Save.** Copy the last command of `--diff` and put your message in it. It says `Saved: 3 files, in the commit …`.
4. **Let it in.** `changes <name>` now ends with the commands to record a review and to let it in. With the module `factory` that one is
   `integrate`: it runs all the checks on a copy first, and says `[PASS] main moved to …`. Without it, it is a `git merge` that nothing checks.
5. **Clean.** The same `changes <name>` now says `It is in main, since the commit …` and gives the command that removes its folder. First it
   names the files that Git ignores there, as `.env`: they go too, and nobody can bring them back. It does not name commits that you made
   there in no branch and then left: `git -C <folder> reflog` shows them. The branch stays: `git branch -d <branch>`.

With one folder and no other, step 5 gives the `git switch` that goes back to the main line.

## What each part says

| You see | It means |
|---|---|
| `checks:` | whether all the checks passed on its last commit, on this computer |
| `review:` | who approved this version. A name is what somebody wrote, not a proof |
| `conflicts` | files that the main line changed too, in the same place. `not known of what is not saved`: save it first |
| `Look at these first` | files that decide the checks, can run by themselves, tell agents what to do, prove something or have the name of a secret. Other files can do harm too |
| `CHANGED, and not in what is shown` | left out, with the reason, as a file with the name of a secret |
| `NOT LOOKED AT` | nobody read it, as another repository inside. Look at it yourself |
| `SAVED, AND NOT AS SHOWN` | the last commit has another version than the folder, and a merge brings that one |
| `Taken as received` | the main line had the same once and changed it later. Look, if you do not expect it |
| `NEXT` | the one thing to do now: save, solve a conflict, review or let in |
| `IN THE WAY` | the folder of the main line has files of its own, not saved, that the merge would write over. Save them there or move them, and ask again. `integrate` refuses for them too, before any check |
| `NOT TEXT` | it cannot be read here, as an image. It enters with the rest: open it |

`It can enter all the same` means that a review is missing and nothing stops you. An open remark stops nothing either.
With a conflict, `NEXT` gives the `git merge` that brings the main line into the change. Correct the files, make the commit and look again.
Under a team policy, the feature is reviewed and `done` before it enters, and `NEXT` follows that order.

## What a save does

It commits, in the branch, exactly the files that `--diff` showed. If one is another now, it says `it is not what was shown, so nothing was
saved`: look again.

**A save runs programs**: the hooks, the signature and the filters of the project, as any commit. `--diff` says so, and names the hooks of
`core.hooksPath` that the change itself writes. Looking runs nothing that others wrote.

It does not save:

- A file with the name of a secret, as `id_rsa`. To see and save it: `--diff --with=<path>`, and copy the command that it gives.
- What was `NOT LOOKED AT`, and what Git ignores. The second is not even named, until its folder goes.
- In the main line, anything but `progress/proofs/` and `progress/changes/`. For the rest, `changes main --diff` gives the commands.

It refuses inside an order or while one works there, without a branch, and with a merge half done, and says how to go on.
An order is known by the variable `SMFF_ORDER`: an agent without it can save and solve in your name.

| Exit | Meaning |
|---|---|
| 0 | done |
| 1 | it failed or refused, and says why. If a hook refused, nothing was saved |
| 2 | the program is missing, or is not the right one. Nothing ran |
| 3 | the files are others now, or the commit is not only what you saw, as when a hook changed it. Read which, and look again |

## If something was cut

Run `changes` again. It says `A save in … was cut` and, after `To go on:`, gives one command. First be sure that no other save works there.
Your files are as they were. `Its commit … was made` means that it was saved; with any other words, look and save again.
If it says `another Git works in …` and none does, delete the `index.lock` that it names.

## Remarks

A remark keeps who, when, the commit and the text of its line. Who is the name that Git has, or `--by=<who>`. A line of a file with the name
of a secret takes no remark. It is in `progress/changes/`, in the folder of the main line if there is one,
and goes to other copies only when you save it (`changes main --diff`) and push. With one folder, save it with `git add progress/changes` and
`git commit`.

It stays with the name of the branch: a new branch with an old name shows the old ones, and one whose branch
went, or has another name now, is counted as `of no change that is here`.

## With a server

`changes` knows what the last `git fetch` brought. Run that first. If the main line of the server is ahead, it gives the command that brings
it. Nothing is pushed: `git push` is yours. What the server merged, also squashed, stops waiting after the next `git fetch`.

## What it does not see

- What is new in the server since the last `git fetch`, a server that is not `origin`, and work in other computers.
- What is inside a submodule or another repository.
- Whether the work is good. It says what is known, and you decide.
