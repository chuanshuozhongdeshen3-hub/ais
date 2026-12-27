PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS apps(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, version TEXT NOT NULL,
 department TEXT NOT NULL, owner TEXT NOT NULL, model TEXT NOT NULL,
 scenario TEXT NOT NULL, status TEXT NOT NULL, updated TEXT NOT NULL,
 revision INTEGER NOT NULL DEFAULT 0, UNIQUE(name,version)
);
CREATE TABLE IF NOT EXISTS reviews(
 id INTEGER PRIMARY KEY, app_id INTEGER NOT NULL REFERENCES apps,
 scores TEXT NOT NULL, veto INTEGER NOT NULL, score REAL NOT NULL,
 level TEXT NOT NULL, note TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS issues(
 id INTEGER PRIMARY KEY, app_id INTEGER NOT NULL REFERENCES apps,
 reason TEXT NOT NULL, due TEXT NOT NULL, reply TEXT, closed TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open ON issues(app_id) WHERE closed IS NULL;
CREATE TABLE IF NOT EXISTS filings(
 app_id INTEGER PRIMARY KEY REFERENCES apps, kind TEXT NOT NULL,
 number TEXT UNIQUE, material TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY, app_id INTEGER NOT NULL REFERENCES apps,
 role TEXT NOT NULL, action TEXT NOT NULL, note TEXT NOT NULL,
 target TEXT NOT NULL, created TEXT NOT NULL, actor TEXT REFERENCES accounts(name)
);
CREATE INDEX IF NOT EXISTS event_lookup ON events(app_id,id);
CREATE INDEX IF NOT EXISTS review_lookup ON reviews(app_id,id);

CREATE TABLE IF NOT EXISTS accounts(
 name TEXT PRIMARY KEY, role TEXT NOT NULL, salt BLOB NOT NULL, verifier BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions(
 token BLOB PRIMARY KEY, account TEXT NOT NULL REFERENCES accounts(name), expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS materials(
 event_id INTEGER PRIMARY KEY REFERENCES events(id), name TEXT NOT NULL, body BLOB NOT NULL
);

CREATE TABLE IF NOT EXISTS lab_models(
 id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, digest TEXT NOT NULL,
 size INTEGER NOT NULL, created TEXT NOT NULL, actor TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lab_books(
 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, revision INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS lab_versions(
 book INTEGER NOT NULL REFERENCES lab_books ON DELETE CASCADE, revision INTEGER NOT NULL,
 items TEXT NOT NULL, actor TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(book, revision)
);
CREATE TABLE IF NOT EXISTS lab_runs(
 id INTEGER PRIMARY KEY, app_id INTEGER REFERENCES apps, revision INTEGER,
 actor TEXT NOT NULL, plan TEXT NOT NULL, bank TEXT NOT NULL,
 source TEXT NOT NULL, judge TEXT, parent INTEGER REFERENCES lab_runs,
 status TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL,
 error TEXT NOT NULL DEFAULT '', review_id INTEGER UNIQUE REFERENCES reviews
);
CREATE UNIQUE INDEX IF NOT EXISTS lab_active ON lab_runs((1)) WHERE status IN ('运行中','暂停中','终止中');
CREATE TABLE IF NOT EXISTS lab_cases(
 run_id INTEGER NOT NULL REFERENCES lab_runs, seq INTEGER NOT NULL,
 question TEXT NOT NULL, answer TEXT, elapsed INTEGER, auto_score INTEGER, reason TEXT,
 score INTEGER, pending INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(run_id,seq)
);
CREATE TABLE IF NOT EXISTS lab_checks(
 id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, seq INTEGER NOT NULL,
 actor TEXT NOT NULL, score INTEGER NOT NULL, note TEXT NOT NULL, created TEXT NOT NULL,
 FOREIGN KEY(run_id,seq) REFERENCES lab_cases
);
CREATE VIEW IF NOT EXISTS lab_weighted AS
 SELECT *, CASE WHEN score IS NOT NULL THEN coalesce(json_extract(question,'$.weight'),1) END AS weight
 FROM lab_cases;
CREATE INDEX IF NOT EXISTS lab_checks_case ON lab_checks(run_id,seq);
CREATE TABLE IF NOT EXISTS lab_standards(
 scope TEXT PRIMARY KEY, bands TEXT NOT NULL, revision INTEGER NOT NULL,
 actor TEXT NOT NULL, updated TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lab_harnesses(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, revision INTEGER NOT NULL,
 archived INTEGER NOT NULL DEFAULT 0
);
-- 版本只追加。指令原文与实际发送的 system 消息一起保存，历史任务无需重新拼接。
CREATE TABLE IF NOT EXISTS lab_harness_versions(
 harness INTEGER NOT NULL REFERENCES lab_harnesses, revision INTEGER NOT NULL,
 name TEXT NOT NULL, prompt TEXT NOT NULL, skills TEXT NOT NULL, system TEXT NOT NULL,
 actor TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(harness,revision)
);
CREATE TABLE IF NOT EXISTS lab_bindings(
 run_id INTEGER PRIMARY KEY REFERENCES lab_runs, harness INTEGER NOT NULL,
 revision INTEGER NOT NULL, baseline INTEGER UNIQUE REFERENCES lab_runs,
 FOREIGN KEY(harness,revision) REFERENCES lab_harness_versions
);

-- V3.4 每个实验引用首任务作为实验编号。轮次和组号独立于配置版本。
CREATE TABLE IF NOT EXISTS lab_trials(
 run_id INTEGER PRIMARY KEY REFERENCES lab_runs, study INTEGER NOT NULL REFERENCES lab_runs,
 experiment TEXT NOT NULL, model_no INTEGER NOT NULL, arm INTEGER NOT NULL, round_no INTEGER NOT NULL,
 label TEXT NOT NULL, effective TEXT, UNIQUE(study,model_no,arm,round_no)
);
CREATE INDEX IF NOT EXISTS trial_order ON lab_trials(study,run_id);

-- 从消融组继续评测时，保留实际发送的指令与被移除的组件。
CREATE TABLE IF NOT EXISTS lab_replays(
 run_id INTEGER PRIMARY KEY REFERENCES lab_runs, effective TEXT NOT NULL
);

-- Agent 运行参数与轨迹独立保存，原有分数和复核记录继续使用 lab_cases。
CREATE TABLE IF NOT EXISTS agent_runs(
 run_id INTEGER PRIMARY KEY REFERENCES lab_runs, setup TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_results(
 run_id INTEGER NOT NULL, seq INTEGER NOT NULL, process_score INTEGER, calls INTEGER NOT NULL,
 blocked INTEGER NOT NULL, audit TEXT NOT NULL, PRIMARY KEY(run_id,seq),
 FOREIGN KEY(run_id,seq) REFERENCES lab_cases
);

-- 构建只在明确登记被测内容变化时递增，独立于台账办理修订号。
CREATE TABLE IF NOT EXISTS quality_builds(
 app_id INTEGER NOT NULL REFERENCES apps, generation INTEGER NOT NULL,
 note TEXT NOT NULL, actor TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(app_id,generation)
);
CREATE TABLE IF NOT EXISTS quality_scopes(
 run_id INTEGER PRIMARY KEY REFERENCES lab_runs, generation INTEGER NOT NULL, stage TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS lab_runs_app ON lab_runs(app_id,id);
CREATE TABLE IF NOT EXISTS quality_evidence(
 run_id INTEGER PRIMARY KEY REFERENCES lab_runs, review_id INTEGER NOT NULL REFERENCES reviews
);
CREATE TABLE IF NOT EXISTS quality_items(
 id INTEGER PRIMARY KEY, app_id INTEGER REFERENCES apps, run_id INTEGER NOT NULL, seq INTEGER NOT NULL,
 signature TEXT NOT NULL, severity TEXT NOT NULL, category TEXT NOT NULL, title TEXT NOT NULL,
 assignee TEXT NOT NULL, due TEXT NOT NULL, acceptance TEXT NOT NULL, state TEXT NOT NULL,
 created TEXT NOT NULL, updated TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
 FOREIGN KEY(run_id,seq) REFERENCES lab_cases, UNIQUE(run_id,seq)
);
CREATE INDEX IF NOT EXISTS quality_by_app ON quality_items(app_id,signature);
CREATE TABLE IF NOT EXISTS quality_tests(
 run_id INTEGER NOT NULL, seq INTEGER NOT NULL, item INTEGER NOT NULL REFERENCES quality_items,
 kind TEXT NOT NULL, PRIMARY KEY(run_id,seq), FOREIGN KEY(run_id,seq) REFERENCES lab_cases
);
CREATE INDEX IF NOT EXISTS quality_by_item ON quality_tests(item,run_id);
CREATE TABLE IF NOT EXISTS quality_events(
 id INTEGER PRIMARY KEY, item INTEGER NOT NULL REFERENCES quality_items, actor TEXT NOT NULL,
 action TEXT NOT NULL, note TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS quality_event_log ON quality_events(item,id);
CREATE TABLE IF NOT EXISTS quality_migrations(name TEXT PRIMARY KEY);

-- V4.3 的验收轮次使用单调递增的任务号，避免同秒重开的时间歧义。
CREATE TABLE IF NOT EXISTS quality_rounds(
 item INTEGER PRIMARY KEY REFERENCES quality_items ON DELETE CASCADE,
 cycle INTEGER NOT NULL, after_run INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS release_rules(
 app_id INTEGER PRIMARY KEY REFERENCES apps, mode TEXT NOT NULL, previous INTEGER REFERENCES apps
);
CREATE TABLE IF NOT EXISTS release_cases(
 id INTEGER PRIMARY KEY, app_id INTEGER NOT NULL REFERENCES apps, fingerprint TEXT NOT NULL,
 run_id INTEGER NOT NULL, seq INTEGER NOT NULL, origin TEXT NOT NULL, note TEXT NOT NULL, created TEXT NOT NULL,
 FOREIGN KEY(run_id,seq) REFERENCES lab_cases, UNIQUE(app_id,fingerprint)
);
CREATE TABLE IF NOT EXISTS release_targets(
 app_id INTEGER NOT NULL REFERENCES apps, generation INTEGER NOT NULL,
 original TEXT NOT NULL, candidate TEXT NOT NULL, actor TEXT NOT NULL,
 note TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(app_id,generation,original)
);
CREATE TABLE IF NOT EXISTS release_waivers(
 review_id INTEGER PRIMARY KEY REFERENCES reviews, owner TEXT NOT NULL, until_day TEXT NOT NULL,
 reason TEXT NOT NULL, items TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS quality_owners(
 item INTEGER PRIMARY KEY REFERENCES quality_items ON DELETE CASCADE, account TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS release_comparisons(
 run_id INTEGER PRIMARY KEY REFERENCES lab_runs
);
