mod library;
mod media;
mod runtime;

use anyhow::{Context, Result, bail, ensure};
use sha2::{Digest, Sha256};
use std::{collections::BTreeMap, env, fs, io, path::Path, process::Command};

fn source_hash(source: &Path) -> Result<String> {
    let mut hasher = Sha256::new();
    io::copy(&mut fs::File::open(source)?, &mut hasher)?;
    Ok(format!("{:x}", hasher.finalize()))
}

fn import(db: &Path, source: &Path, times: &[String]) -> Result<Vec<i64>> {
    let runtime = runtime::Runtime::load()?;
    let mut python = Command::new(runtime.ocr_python()?);
    runtime.command_env(&mut python);
    let source = fs::canonicalize(source)?;
    let sha = source_hash(&source)?;
    let timeline = media::Timeline::probe(&source)?;
    let dir = tempfile::tempdir()?;
    let mut frames = BTreeMap::new();
    for ms in times {
        let pts = timeline.pts_at(
            ms.parse()
                .context("times must be nonnegative integer milliseconds")?,
        )?;
        frames
            .entry(pts)
            .or_insert_with(|| dir.path().join(format!("{pts}.png")));
    }
    let supplemental = if frames.is_empty() {
        let (regular, supplemental) = timeline.sample(&source, dir.path())?;
        frames = regular;
        supplemental
    } else {
        media::decode(&source, timeline.video(), &frames, dir.path())?;
        BTreeMap::new()
    };
    media::execute(
        python
            .args(["-I", "-c", include_str!("ocr_worker.py")])
            .arg(dir.path()),
    )?;
    let mut ocr: library::Ocr = serde_json::from_slice(&fs::read(dir.path().join("ocr.json"))?)?;
    // Only supplemental frames must earn their storage and downstream inference cost.
    // Regular scene/cadence frames and explicitly requested blanks are always retained.
    for (pts, path) in supplemental {
        let key = pts.to_string();
        if ocr
            .frames
            .get(&key)
            .context("missing supplemental OCR result")?
            .is_empty()
        {
            ocr.frames.remove(&key);
        } else {
            frames.insert(pts, path);
        }
    }
    ensure!(source_hash(&source)? == sha, "source changed during import");
    library::store(db, &source, &sha, timeline.video(), &frames, ocr)
}

fn main() -> Result<()> {
    let args: Vec<String> = env::args().skip(1).collect();
    let usage = "goodq COMMAND LIBRARY [arguments]\n  ingest LIB FILE [--speaker-context ORIGINAL.wav START_MS] | promote LIB JOB | recordings LIB | timeline LIB JOB\n  find|similar|semantic|sounds|ask LIB QUERY | serve LIB [PORT]\n  correct LIB ID TEXT | reindex LIB | relink LIB JOB FILE | withdraw|export LIB JOB | backup LIB NEW_FOLDER | related LIB ID | forget LIB JOB SOURCE_SHA256\n  person LIB NAME | people LIB | assign LIB FACE PERSON|unknown | appearances LIB PERSON | matches LIB FACE_OR_VOICE | event LIB TITLE EVIDENCE...\n  import OCR.sqlite VIDEO [MS...] | frames OCR.sqlite | search OCR.sqlite TEXT | open OCR.sqlite FRAME_ID OUTPUT.png";
    if args == ["--help"] || args == ["-h"] {
        println!("{usage}");
        println!(
            "  sightings LIB OBJECT | review-sighting LIB OBJECT CANDIDATE confirmed|rejected|candidate"
        );
        println!("  sighting-references LIB | serve-review LIB [PORT]");
        println!("  voice-suggestions LIB VOICE");
        println!("  sequence LIB OBJECT_A OBJECT_B [JOB [START END]]");
        println!("  history-options LIB | history-compare LIB REFERENCE EVENT");
        println!(
            "  find-month|save-month-view LIB MONTH [PERSON_ID] | month-views LIB | open-month-view LIB VIEW_KEY"
        );
        println!(
            "  filming-dates LIB JOB | review-month LIB JOB SPEECH_ID SPOKEN_DATE OCR_ID OVERLAY_DATE"
        );
        return Ok(());
    }
    let [action, library, rest @ ..] = args.as_slice() else {
        bail!(usage)
    };
    let db = Path::new(library);
    if matches!(
        action.as_str(),
        "ingest"
            | "promote"
            | "find"
            | "timeline"
            | "recordings"
            | "correct"
            | "reindex"
            | "relink"
            | "similar"
            | "sounds"
            | "serve"
            | "people"
            | "person"
            | "assign"
            | "appearances"
            | "matches"
            | "voice-suggestions"
            | "export"
            | "withdraw"
            | "semantic"
            | "ask"
            | "backup"
            | "related"
            | "forget"
            | "event"
            | "sightings"
            | "review-sighting"
            | "sighting-references"
            | "serve-review"
            | "filming-dates"
            | "find-month"
            | "save-month-view"
            | "month-views"
            | "open-month-view"
            | "sequence"
            | "history-options"
            | "history-compare"
            | "review-month"
    ) {
        let dir = tempfile::tempdir()?;
        for (name, data) in [
            ("app.py", include_str!("app.py")),
            ("catalog.py", include_str!("catalog.py")),
            ("perception.py", include_str!("perception.py")),
            ("reader.py", include_str!("reader.py")),
            ("reader.html", include_str!("reader.html")),
            ("inference.py", include_str!("inference.py")),
            ("model-lock.json", include_str!("model-lock.json")),
            ("staging.py", include_str!("staging.py")),
            ("snapshot.py", include_str!("snapshot.py")),
            ("voice.py", include_str!("voice.py")),
            ("voice-review.json", include_str!("voice-review.json")),
            ("tracks.py", include_str!("tracks.py")),
            ("sightings.py", include_str!("sightings.py")),
            ("filming_dates.py", include_str!("filming_dates.py")),
            ("filming-dates.js", include_str!("filming-dates.js")),
            ("claims.py", include_str!("claims.py")),
            ("sequence.py", include_str!("sequence.py")),
            ("sequence.js", include_str!("sequence.js")),
            ("history.py", include_str!("history.py")),
            ("history.js", include_str!("history.js")),
            ("evidence.js", include_str!("evidence.js")),
            ("object_appearance.py", include_str!("object_appearance.py")),
        ] {
            fs::write(dir.path().join(name), data)?;
        }
        let exe = env::current_exe()?;
        let base = exe.parent().context("missing application directory")?;
        let runtime = base.join("runtime/python.exe");
        let python = env::var_os("GOODQ_PYTHON").unwrap_or_else(|| {
            if runtime.is_file() {
                runtime.into_os_string()
            } else {
                "python".into()
            }
        });
        let mut command = Command::new(python);
        runtime::Runtime::load()?.command_env(&mut command);
        let ffmpeg = base.join("ffmpeg/bin");
        if ffmpeg.is_dir() {
            let inherited = env::var_os("PATH").unwrap_or_default();
            command.env(
                "PATH",
                env::join_paths(std::iter::once(ffmpeg).chain(env::split_paths(&inherited)))?,
            );
        }
        let status = command
            .arg("-I")
            .arg(dir.path().join("app.py"))
            .arg(env::current_exe()?)
            .args(&args)
            .status()?;
        ensure!(status.success(), "library command failed ({status})");
        return Ok(());
    }
    let value = match (action.as_str(), rest) {
        ("import", [source, times @ ..]) => {
            serde_json::to_value(import(db, Path::new(source), times)?)?
        }
        ("frames", []) => serde_json::to_value(library::frames(&library::reader(db)?)?)?,
        ("search", [text]) => serde_json::to_value(library::search(&library::reader(db)?, text)?)?,
        ("open", [id, dest]) => {
            library::open_frame(&library::reader(db)?, id.parse()?, Path::new(dest))?;
            return Ok(());
        }
        _ => bail!(usage),
    };
    println!("{value}");
    Ok(())
}
