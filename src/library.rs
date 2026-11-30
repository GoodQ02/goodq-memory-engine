use crate::media::Video;
use anyhow::{Context, Result, ensure};
use rusqlite::{Connection, OpenFlags, TransactionBehavior, params};
use serde::Deserialize;
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{collections::BTreeMap, fs, io::Write, path::Path};

const APP_ID: i64 = 0x47514f31;
const SCHEMA: &str = "
CREATE TABLE sources (sha TEXT PRIMARY KEY, path TEXT NOT NULL);
CREATE TABLE frames (
 id INTEGER PRIMARY KEY, source_sha TEXT NOT NULL REFERENCES sources(sha),
 stream INTEGER NOT NULL, time_base TEXT NOT NULL, pts INTEGER NOT NULL, width INTEGER NOT NULL,
 height INTEGER NOT NULL, profile TEXT NOT NULL, png BLOB NOT NULL, png_sha TEXT NOT NULL,
 UNIQUE (source_sha,stream,time_base,pts,profile));
CREATE VIRTUAL TABLE regions USING fts5(text,frame_id UNINDEXED,bbox UNINDEXED,score UNINDEXED);";

#[derive(Deserialize)]
pub struct Ocr {
    pub profile: Value,
    pub frames: BTreeMap<String, Vec<Region>>,
}

#[derive(Deserialize)]
pub struct Region {
    text: String,
    bbox: [i64; 4],
    score: f64,
}

pub fn store(
    db: &Path,
    source: &Path,
    sha: &str,
    video: &Video,
    frames: &BTreeMap<i64, std::path::PathBuf>,
    ocr: Ocr,
) -> Result<Vec<i64>> {
    let mut con = Connection::open(db)?;
    con.pragma_update(None, "foreign_keys", true)?;
    let tx = con.transaction_with_behavior(TransactionBehavior::Immediate)?;
    let id: i64 = tx.pragma_query_value(None, "application_id", |row| row.get(0))?;
    if id == 0 {
        let count: i64 = tx.query_row("SELECT count(*) FROM sqlite_master", [], |r| r.get(0))?;
        ensure!(count == 0, "destination is an unrelated database");
        tx.execute_batch(SCHEMA)?;
        tx.pragma_update(None, "application_id", APP_ID)?;
    } else {
        ensure!(id == APP_ID, "unrecognized library format");
    }
    tx.execute(
        "INSERT INTO sources VALUES(?1,?2) ON CONFLICT(sha) DO NOTHING",
        params![sha, source.to_str().context("invalid source pathname")?],
    )?;
    ensure!(ocr.frames.len() == frames.len(), "incomplete OCR response");
    let mut ids = Vec::new();
    let profile = serde_json::to_string(&ocr.profile)?;
    for (pts, path) in frames {
        let regions = ocr
            .frames
            .get(&pts.to_string())
            .context("missing OCR response for frame")?;
        let png = fs::read(path)?;
        let png_sha = format!("{:x}", Sha256::digest(&png));
        let inserted = tx.execute("INSERT INTO frames(source_sha,stream,time_base,pts,width,height,profile,png,png_sha)
            VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(source_sha,stream,time_base,pts,profile) DO NOTHING",
            params![sha,video.index,video.time_base,pts,video.width,video.height,profile,png,png_sha])?;
        let (id, existing_sha): (i64, String) = tx.query_row(
            "SELECT id,png_sha FROM frames
            WHERE source_sha=? AND stream=? AND time_base=? AND pts=? AND profile=?",
            params![sha, video.index, video.time_base, pts, profile],
            |r| Ok((r.get(0)?, r.get(1)?)),
        )?;
        ensure!(
            existing_sha == png_sha,
            "decoded image changed for an existing frame"
        );
        if inserted == 1 {
            for region in regions {
                let [x0, y0, x1, y1] = region.bbox;
                ensure!(
                    0 <= x0
                        && x0 < x1
                        && x1 <= i64::from(video.width)
                        && 0 <= y0
                        && y0 < y1
                        && y1 <= i64::from(video.height),
                    "invalid OCR box"
                );
                tx.execute(
                    "INSERT INTO regions(text,frame_id,bbox,score) VALUES(?,?,?,?)",
                    params![
                        region.text,
                        id,
                        serde_json::to_string(&region.bbox)?,
                        region.score
                    ],
                )?;
            }
        }
        ids.push(id);
    }
    tx.commit()?;
    Ok(ids)
}

pub fn reader(path: &Path) -> Result<Connection> {
    let db = Connection::open_with_flags(path, OpenFlags::SQLITE_OPEN_READ_ONLY)?;
    let id: i64 = db.pragma_query_value(None, "application_id", |r| r.get(0))?;
    ensure!(id == APP_ID, "unrecognized library");
    Ok(db)
}

pub fn frames(db: &Connection) -> Result<Vec<Value>> {
    let mut q = db.prepare("SELECT id,source_sha,stream,time_base,pts,width,height,profile,png_sha,
        (SELECT count(*) FROM regions WHERE frame_id=f.id) FROM frames f ORDER BY source_sha,stream,pts,id")?;
    let mut rows = q.query([])?;
    let mut out = Vec::new();
    while let Some(r) = rows.next()? {
        out.push(json!({"id":r.get::<_,i64>(0)?, "source_sha256":r.get::<_,String>(1)?,
            "stream":r.get::<_,i64>(2)?, "time_base":r.get::<_,String>(3)?, "pts":r.get::<_,i64>(4)?,
            "width":r.get::<_,u32>(5)?, "height":r.get::<_,u32>(6)?,
            "profile":serde_json::from_str::<Value>(&r.get::<_,String>(7)?)?,
            "png_sha256":r.get::<_,String>(8)?, "region_count":r.get::<_,i64>(9)?}));
    }
    Ok(out)
}

pub fn search(db: &Connection, text: &str) -> Result<Vec<Value>> {
    ensure!(!text.trim().is_empty(), "empty search");
    let phrase = format!("\"{}\"", text.replace('"', "\"\""));
    let mut q = db.prepare(
        "SELECT text,frame_id,bbox,score FROM regions WHERE regions MATCH ?
                            ORDER BY rank,frame_id,rowid",
    )?;
    let mut rows = q.query([phrase])?;
    let mut out = Vec::new();
    while let Some(r) = rows.next()? {
        out.push(json!({"text":r.get::<_,String>(0)?,"frame_id":r.get::<_,i64>(1)?,
            "bbox":serde_json::from_str::<Value>(&r.get::<_,String>(2)?)?, "score":r.get::<_,f64>(3)?}));
    }
    Ok(out)
}

pub fn open_frame(db: &Connection, id: i64, output: &Path) -> Result<()> {
    let (png, sha): (Vec<u8>, String) =
        db.query_row("SELECT png,png_sha FROM frames WHERE id=?", [id], |r| {
            Ok((r.get(0)?, r.get(1)?))
        })?;
    ensure!(
        format!("{:x}", Sha256::digest(&png)) == sha,
        "stored frame failed checksum"
    );
    let parent = output
        .parent()
        .filter(|p| !p.as_os_str().is_empty())
        .unwrap_or(Path::new("."));
    let mut file = tempfile::NamedTempFile::new_in(parent)?;
    file.write_all(&png)?;
    file.persist_noclobber(output)?;
    Ok(())
}
