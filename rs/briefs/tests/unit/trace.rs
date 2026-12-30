use super::*;

#[test]
fn r3_a_test_names_its_requirements_at_the_start() {
    let text = r#"
fn r1_r2_reads() {}
async def test_h1_r3_x(): pass
func TestR4_go() {}
fn saves_r9_x() {}
fn r9() {}
it("R5, R6: can't \"lose\"", f)
test.only.each([["a)", '(']])('R7 %s', f)
it.each`
  a | b
`(`R8
 waits`, f)
await('R9 no'); test('it is R9'); test('R9x'); test(name)
test('R9 is not closed
"#;
    let found: Vec<_> = tests_of(text).into_iter().map(|(numbers, name, _)| (numbers, name)).collect();
    let all = [
        (vec![1, 2], "r1_r2_reads"),
        (vec![3], "test_h1_r3_x"),
        (vec![4], "TestR4_go"),
        (vec![5, 6], "R5, R6: can't \"lose\""),
        (vec![7], "R7 %s"),
        (vec![8], "R8 waits"),
    ];
    assert_eq!(found, all.map(|(numbers, name)| (numbers, name.to_string())));
}

#[test]
fn r3_a_test_that_is_off_or_in_a_comment_is_none() {
    let text = r#"
#[test]
#[ignore = "the fn is slow"]
// why
fn r1_a() {}
#[test] #[ignore] fn r1_b() {}
#[cfg_attr(windows, ignore)]
fn r2_a() {}
@unittest.skip("later")
@other
async def test_r1_c(): pass
def test_r2_b(): pass
@pytest.mark.skipif(sys.platform == "win32", reason="skip")
def test_r2_c(): pass
    // fn r1_d() {}
# def test_r1_e(): pass
 * it('R1 f', f)
it.skip('R1 g', f); test.todo('R1 h'); test.skip.each([1])('R1 i', f)
it.failing('R2 d', f)
"#;
    let found: Vec<_> = tests_of(text).into_iter().map(|(_, name, _)| name).collect();
    assert_eq!(found, ["r2_a", "test_r2_b", "test_r2_c", "R2 d"]);
}
