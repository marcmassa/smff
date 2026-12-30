use super::*;
use crate::values::dict;

#[test]
fn a_plan_that_was_cut_is_none_and_a_whole_result_is_a_pass() {
    let end = |name, state: &str, output: &str| Answers::change_ended(name, dict!("state" => state, "output" => output));
    let plan = end("plan", "limit", "note\n{\"plan_digest\": \"a\"}\n");
    assert_eq!(text(&plan, "state"), Some("pass"));
    for cut in ["", "digest\": \"a\"}\n", "[1]\n"] {
        let said = end("modules-plan", "pass", cut);
        assert_eq!((text(&said, "state"), text(&said, "why")), (Some("fail"), Some("large")), "{cut}");
        assert_eq!(text(&end("update", "limit", cut), "state"), Some("limit"));
    }
    assert_eq!(text(&end("undo", "fail", "{}"), "state"), Some("fail"));
}
