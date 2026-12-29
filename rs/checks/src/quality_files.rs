use super::*;
use base::json::parse_bytes;
use kernel::{look, workflow_store::parse_json};

pub(super) fn read(root: &Path, name: &str) -> Found<Option<String>> {
    checked_read(root, name, || {})
}

fn checked_read(root: &Path, name: &str, after_read: impl FnOnce()) -> Found<Option<String>> {
    let stamp = || look::entry(&root.join(name)).map(|m| m.as_ref().map(base::files::mark_of));
    let before = stamp()?;
    let data = safe_fs::read_text(root, &Name::new(name)?).map_err(|e| Trouble::Other(format!("{name}: {e}")))?;
    after_read();
    if before != stamp()? || before.is_some() != data.is_some() {
        return wrong(format!("{name} changed while being read"));
    }
    Ok(data)
}

#[test]
fn r4_declaration_replaced_during_read() {
    use std::fs;
    let root = crate::test_folder("read");
    let file = root.join("config");
    let other = root.join("new");
    fs::write(&file, "{}").unwrap();
    fs::write(&other, "[]").unwrap();
    let result = checked_read(&root, "config", || fs::rename(other, file).unwrap());
    fs::remove_dir_all(root).unwrap();
    assert!(result.unwrap_err().said().contains("config changed while being read"));
}

// Project tool configuration follows links, unlike the harness declarations.
fn config(root: &Path, name: &str) -> Found<Option<String>> {
    let file = root.join(name);
    let Some(meta) = look::seen(&file)? else { return Ok(None) };
    if meta.is_dir() {
        return Ok(None);
    }
    let Some(bytes) = look::read(&file, LIST)? else { return wrong(format!("{name} disappeared")) };
    kernel::python::utf8(bytes).map(Some).map_err(|e| Trouble::Other(format!("{name}: {e}")))
}

pub(crate) fn manifest(root: &Path) -> Found<Value> {
    let name = optional::MANIFEST;
    let Some(text) = read(root, name)? else { return Ok(Dict(vec![])) };
    parse_json(&text, name)
}

// Frame raw names and bytes. The stack runner keeps one unterminated line.
const COMPILE: &str = r#"
import os,sys,json
f=sys.stdin.buffer
errors=[]
for line in f:
    n,size=map(int,line.split())
    path=os.fsdecode(f.read(n))
    data=f.read(size)
    if len(data)!=size: raise EOFError(path)
    try: compile(data,path,'exec')
    except (SyntaxError,ValueError,OSError) as e: errors.append(str(e))
    except (MemoryError,RecursionError) as e: errors.append(type(e).__name__+': '+str(e))
    else: errors.append(None)
print(json.dumps(errors),end='')
"#;

fn syntax(files: &[PathBuf], output: &mut Output) -> Found<bool> {
    let sources: Vec<_> = files.iter().filter(|p| p.extension().is_some_and(|s| s == "py")).collect();
    if sources.is_empty() {
        output.say(format_args!("[SKIP] python-syntax (required): no Python sources"));
        return Ok(true);
    }
    let (reader, mut write) = io::pipe()?;
    let mut cmd = launch();
    cmd.argv = ["python3", "-I", "-B"].map(Into::into).into();
    // Isolation excludes project imports, but also masks the caller's warning policy.
    if let Some(filters) = env::var_os("PYTHONWARNINGS") {
        for filter in from_os(&filters).split(',').filter(|s| !s.is_empty()) {
            cmd.argv.extend(["-W".into(), path(filter).into_os_string()]);
        }
    }
    cmd.argv.extend([OsString::from("-c"), COMPILE.into()]);
    cmd.stdin = reader.into();
    let mut failed = vec![];
    let send = || -> Found<()> {
        for (i, p) in sources.iter().enumerate() {
            let name = p.as_os_str().as_encoded_bytes();
            let bytes = match look::read(p, LIST) {
                Ok(Some(b)) => b,
                Ok(None) => return wrong(p.display().to_string()),
                Err(e) => {
                    failed.push((i, Text(e.to_string())));
                    vec![]
                }
            };
            writeln!(write, "{} {}", name.len(), bytes.len())?;
            write.write_all(name)?;
            write.write_all(&bytes)?;
        }
        drop(write);
        Ok(())
    };
    let reply = std::thread::scope(|scope| {
        let input = scope.spawn(send);
        let out = stacks::run(cmd, Duration::from_secs(60), stacks::Action::Up, false, &turns::stopped)?;
        io::stderr().write_all(&out.stderr)?;
        if !out.status.success() {
            return wrong(out.status.to_string());
        }
        input.join().unwrap()?;
        match parse_bytes(&out.stdout) {
            Some(List(list)) if list.len() == sources.len() && list.iter().all(|v| matches!(v, Null | Text(_))) => Ok(list),
            _ => wrong("missing or invalid compiler results"),
        }
    });
    let label = "python-syntax (required)";
    let mut errors = match reply {
        Ok(v) => v,
        Err(e) => {
            output.say(format_args!("[FAIL] {label}: python3: {e}"));
            return Ok(false);
        }
    };
    for (i, e) in failed {
        errors[i] = e
    }
    let mut passed = true;
    for (p, e) in sources.iter().zip(errors) {
        if let Text(reason) = e {
            output.say(format_args!("[FAIL] {label}: {}: {reason}", p.display()));
            passed = false;
        }
    }
    if passed {
        output.say(format_args!("[PASS] {label}: {} files", sources.len()));
    }
    Ok(passed)
}

pub(super) fn discover(root: &Path, mode: &str, output: &mut Output) -> Found<(bool, Vec<Check>)> {
    let files = if matches!(mode, "all" | "py") { inputs::source_files(root)? } else { vec![] };
    let has = |name: &str| files.contains(&root.join(name));
    let mut checks = vec![];
    let mut add = |id: &str, cmd: &[&str]| {
        let mut fields =
            vec![("id".into(), Text(id.into())), ("command".into(), List(cmd.iter().map(|s| Text((*s).into())).collect()))];
        if id == "tflint" {
            fields.push(("required".into(), Bool(false)))
        }
        checks.push(Dict(fields))
    };
    let mut ready = true;
    if matches!(mode, "all" | "py") {
        ready = syntax(&files, output)?;
        let mut configured = has("pytest.ini") || has(".pytest.ini");
        for name in ["pyproject.toml", "tox.ini", "setup.cfg"] {
            if let Some(text) = config(root, name)? {
                configured |= ["[tool.pytest.ini_options]", "[pytest]", "[tool:pytest]"].iter().any(|s| text.contains(s));
            }
        }
        if configured {
            let mut python = root.join(".venv/bin/python");
            if !inputs::inspect(&python, &python)?.is_some_and(|m| m.is_file()) {
                use rustix::fs::{Access, access};
                python = env::split_paths(&env::var_os("PATH").unwrap_or_default())
                    .map(|dir| dir.join("python3"))
                    .find(|p| access(p, Access::EXEC_OK).is_ok() && matches!(look::seen(p),Ok(Some(m)) if m.is_file()))
                    .unwrap_or_else(|| path("python3"));
            }
            add("pytest", &[&from_os(python.as_os_str()), "-m", "pytest", "-q"]);
        } else {
            output.say(format_args!("[SKIP] pytest (optional): no pytest configuration; framework suites run separately"));
        }
    }
    if mode == "all" {
        if files.iter().any(|p| p.extension().is_some_and(|s| s == "tf")) {
            add("terraform-format", &["terraform", "fmt", "-check", "-recursive"]);
            add("terraform-validate", &["terraform", "validate"]);
            add("tflint", &["tflint", "--recursive"]);
        } else {
            output.say(format_args!("[SKIP] terraform (optional): no Terraform sources"));
        }
        let charts = root.join("charts");
        let folder = |p: &Path| look::seen(p).map(|m| m.is_some_and(|m| m.is_dir()));
        if folder(&charts)? {
            let real = charts.canonicalize()?;
            for (name, _) in
                safe_fs::list(real.parent().unwrap_or(root), &Name::new(&from_os(real.file_name().unwrap_or_default()))?)?
            {
                let p = charts.join(path(&name));
                if folder(&p)? {
                    add(&format!("helm-{name}"), &["helm", "lint", &from_os(p.as_os_str())]);
                }
            }
        } else {
            output.say(format_args!("[SKIP] helm (optional): no charts directory"));
        }
    }
    if matches!(mode, "all" | "go") {
        let module = if mode == "go" {
            look::entry(&root.join("go.mod"))?.is_some_and(|m| !m.is_dir() && !m.is_symlink())
        } else {
            has("go.mod")
        };
        if module {
            add("go-build", &["go", "build", "./..."]);
            add("go-vet", &["go", "vet", "./..."]);
            add("go-test", &["go", "test", "./...", "-race", "-count=1"]);
        } else {
            output.say(format_args!("[SKIP] go (optional): no go.mod"));
        }
    }
    if matches!(mode, "all" | "ts") {
        let Some(text) = config(root, "package.json")? else {
            output.say(format_args!("[SKIP] npm (optional): no package.json"));
            return Ok((ready, checks));
        };
        let pkg = parse_json(&text, "package.json")?;
        if pkg.dict().is_none() {
            return wrong("package.json must be an object");
        }
        for name in ["build", "test"] {
            let found = match pkg.get("scripts") {
                None => false,
                Some(Text(s)) => s.contains(name),
                Some(List(v)) => v.iter().any(|x| x.text() == Some(name)),
                Some(v @ Dict(_)) => v.get(name).is_some(),
                _ => return wrong("package.json: invalid scripts"),
            };
            if !found {
                output.say(format_args!("[SKIP] npm-{name} (optional): script not declared"));
                continue;
            }
            let mut cmd = vec!["npm", "run", name];
            if name == "test"
                && (look::seen(&root.join("vitest.config.js"))?.is_some()
                    || look::seen(&root.join("vitest.config.ts"))?.is_some())
            {
                cmd.extend(["--", "--run"])
            }
            add(&format!("npm-{name}"), &cmd);
        }
    }
    Ok((ready, checks))
}
