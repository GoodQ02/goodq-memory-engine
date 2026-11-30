mod library;
mod media;

use anyhow::{Context, Result, bail, ensure};
use sha2::{Digest, Sha256};
use std::{collections::BTreeMap, env, fs, io, path::Path, process::Command};

fn source_hash(source: &Path) -> Result<String> {
    let mut hasher = Sha256::new();
    io::copy(&mut fs::File::open(source)?, &mut hasher)?;
    Ok(format!("{:x}", hasher.finalize()))
}

fn import(db: &Path, source: &Path, times: &[String]) -> Result<Vec<i64>> {
    let python =
        env::var_os("GOODQ_OCR_PYTHON").context("set GOODQ_OCR_PYTHON to the OCR interpreter")?;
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
    media::decode(&source, timeline.video(), &frames, dir.path())?;
    media::execute(
        Command::new(python)
            .args(["-I", "-c", include_str!("ocr_worker.py")])
            .arg(dir.path()),
    )?;
    let ocr = serde_json::from_slice(&fs::read(dir.path().join("ocr.json"))?)?;
    ensure!(source_hash(&source)? == sha, "source changed during import");
    library::store(db, &source, &sha, timeline.video(), &frames, ocr)
}

fn main() -> Result<()> {
    let args: Vec<String> = env::args().skip(1).collect();
    let usage = "goodq import LIB VIDEO MS... | frames LIB | search LIB TEXT | open LIB FRAME_ID OUTPUT.png";
    let [action, library, rest @ ..] = args.as_slice() else {
        bail!(usage)
    };
    let db = Path::new(library);
    let value = match (action.as_str(), rest) {
        ("import", [source, times @ ..]) if !times.is_empty() => {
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
