use super::*;
fn server() -> Arc<Answers> {
    Arc::new(Answers::new(crate::projects::Projects::idle("/fixture"), None))
}

#[test]
fn no_new_preview_after_closing() {
    let answers = server();
    answers.stop();
    assert_eq!(answers.act(dict!("action"=>"remove","project"=>"/fixture")), refused("closing"));
}

#[test]
fn closing_during_preview_discards_the_code() {
    let answers = server();
    let reply = dict!("preview"=>dict!("code"=>"unused"),"ticket"=>dict!("seal"=>"before"));
    answers.close_actions();
    assert_eq!(answers.finish_preview(Value::Null, Some(reply)), refused("closing"));
    assert!(locked(&answers.actions.queue.book).ready.is_empty());
}

#[test]
fn codes_expire_by_wall_time_both_directions() {
    let now = SystemTime::now();
    let token = Ready { request: Value::Null, preview: Value::Null, ticket: Value::Null, made: now };
    assert!(token.fresh(now + Duration::from_secs(600)));
    assert!(!token.fresh(now + Duration::from_secs(601)));
    assert!(!token.fresh(now - Duration::from_secs(1)));
}
