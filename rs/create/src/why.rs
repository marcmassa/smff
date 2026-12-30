//! What stops a command. The panel reads the words: they do not change.
use base::error::Trouble;

pub enum Stop {
    /// Nothing was changed, and a word says why.
    Refused(&'static str),
    Failed(Trouble),
}

pub type Done<T> = Result<T, Stop>;

impl From<Trouble> for Stop {
    fn from(error: Trouble) -> Self {
        Self::Failed(error)
    }
}

pub fn of(word: &str) -> &'static str {
    match word {
        "empty" => "paste the whole path",
        "text" => "it is not valid text: paste the whole path",
        "relative" => "begin with / or ~/",
        "windows" => r"in WSL, C:\ is /mnt/c/",
        "source" => "this is not the copy of SMFF: use the one there",
        "name" => {
            "up to 100 bytes, all of them seen, without / \\ : * ? \" < > |, nor . - ~ at its start, nor a dot or a space at its end"
        }
        "gone" => "its folder is not there: make it, or connect its disk",
        "closed" => "you may not write there: give yourself permission, or choose another",
        "inside" => "it is in a repository, a project or SMFF: choose a folder out of it",
        "begun" => "a project was begun there: add it to the list, and go on",
        "taken" => "something is there: choose another name. For what exists, see .agents/INSTALL.md",
        "full" => "the disk has less than 50 MB free",
        "words" => "say what you want to build, in at most 40000 bytes",
        "strange" => "something there is neither of SMFF nor a document: --step names it",
        "step" => "it is at another step: see --step",
        "own" => "your own agent has it, for good",
        "over" => "it is ready already",
        "begins" => {
            "the setting up began, so hooks can be there and no order is sent: write what is left, agree and set it up again, or go on \
             with your own agent"
        }
        "order" => "only a person agrees, and this is inside an order",
        "changed" => "the page is not the one that was read: read it again",
        "signed" => "somebody else signed it: ask for a change that takes it out, or go on with your own agent",
        "by" => "write a name, in one line of plain text",
        "moved" => "something changed meanwhile, and was not written over: set it up again",
        "clis" => "it began with other agent programs: go on with those",
        "lost" => "what was set up is another now: go on with your own agent",
        "version" => {
            "it was begun with another version of SMFF: go on with your own agent (--own), or create the project again in another folder"
        }
        _ => "it cannot be done",
    }
}
