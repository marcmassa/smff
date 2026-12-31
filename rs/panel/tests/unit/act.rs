use super::*;
fn server() -> Arc<Answers> {
    Arc::new(Answers::new(crate::projects::Projects::idle("/fixture"), None))
}

#[test]
fn r8_without_room_there_are_no_assets_data_or_actions() {
    let answers = server();
    assert!(answers.pages.get("/room/room.js").is_none());
    assert!(answers.names("/room").is_none());
    for action in ["room-free", "room-builds"] {
        assert_eq!(answers.act(dict!("action" => action, "project" => "/fixture")), refused("action"));
    }
}

#[test]
fn r13_without_talk_there_are_no_data_or_actions() {
    let answers = server();
    assert!(["/talks", "/talk"].iter().all(|address| answers.names(address).is_none()));
    for action in ["talk-begin", "talk-answer"] {
        assert_eq!(answers.act(dict!("action" => action, "project" => "/fixture")), refused("action"));
    }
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
