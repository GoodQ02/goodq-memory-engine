use anyhow::{Context, Result, bail, ensure};
use serde::Deserialize;
use std::{
    collections::BTreeMap,
    path::{Path, PathBuf},
    process::Command,
};

fn media_command(name: &str) -> Command {
    if let Ok(exe) = std::env::current_exe()
        && let Some(base) = exe.parent()
    {
        let bundled = base.join("ffmpeg/bin").join(format!("{name}.exe"));
        if bundled.is_file() {
            return Command::new(bundled);
        }
    }
    Command::new(name)
}

pub fn execute(command: &mut Command) -> Result<Vec<u8>> {
    let program = command.get_program().to_string_lossy().into_owned();
    let output = command
        .output()
        .with_context(|| format!("launch {program}"))?;
    if !output.status.success() {
        bail!(
            "{program}: {}\n{}",
            output.status,
            String::from_utf8_lossy(&output.stderr)
        );
    }
    Ok(output.stdout)
}

#[derive(Deserialize)]
pub struct Video {
    pub index: i64,
    pub time_base: String,
    pub width: u32,
    pub height: u32,
}

#[derive(Deserialize)]
struct Picture {
    best_effort_timestamp: i64,
    duration: Option<i64>,
}

#[derive(Deserialize)]
pub struct Timeline {
    streams: Vec<Video>,
    frames: Vec<Picture>,
}

pub type FramePaths = BTreeMap<i64, PathBuf>;

impl Timeline {
    pub fn probe(source: &Path) -> Result<Self> {
        let data = execute(
            media_command("ffprobe")
                .args(["-protocol_whitelist", "file,pipe"])
                .args([
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_streams",
                    "-show_frames",
                    "-show_entries",
                    "stream=index,time_base,width,height:frame=best_effort_timestamp,duration",
                    "-of",
                    "json",
                ])
                .arg(source),
        )?;
        let result: Self = serde_json::from_slice(&data)?;
        ensure!(
            result.streams.len() == 1 && !result.frames.is_empty(),
            "no decodable video stream"
        );
        ensure!(
            result
                .frames
                .windows(2)
                .all(|f| f[0].best_effort_timestamp < f[1].best_effort_timestamp),
            "ambiguous video presentation timestamps"
        );
        Ok(result)
    }

    pub fn video(&self) -> &Video {
        &self.streams[0]
    }

    pub fn sample(&self, source: &Path, dir: &Path) -> Result<(FramePaths, FramePaths)> {
        let stream = self.video();
        let last = self
            .frames
            .last()
            .context("missing video frames")?
            .best_effort_timestamp;
        // Record completed low-motion intervals during the ordinary scene/cadence pass.
        // The first frame after a hold carries its duration; that frame can already be blank.
        let graph = format!(
            "[0:{}]settb={},split[detect][pictures];\
             [detect]freezedetect=n=-50dB:d=0.16,metadata=mode=print:key=lavfi.freezedetect.freeze_duration:file=-,nullsink;\
             [pictures]select='isnan(prev_selected_t)+gte(t-prev_selected_t,5)+gt(scene,0.32)*gte(t-prev_selected_t,1)+eq(pts,{last})'[out]",
            stream.index, stream.time_base
        );
        let changes = execute(
            media_command("ffmpeg")
                .args(["-protocol_whitelist", "file,pipe"])
                .args(["-v", "error", "-nostdin", "-copyts", "-noautorotate", "-i"])
                .arg(source)
                .args([
                    "-filter_complex",
                    &graph,
                    "-map",
                    "[out]",
                    "-fps_mode",
                    "passthrough",
                    "-enc_time_base",
                    "filter",
                    "-pix_fmt",
                    "rgb24",
                    "-frame_pts",
                    "1",
                    "-c:v",
                    "png",
                ])
                .arg(dir.join("%d.png")),
        )?;
        let mut frames = BTreeMap::new();
        for entry in std::fs::read_dir(dir)? {
            let path = entry?.path();
            let pts = path
                .file_stem()
                .and_then(|s| s.to_str())
                .context("invalid frame filename")?
                .parse::<i64>()?;
            ensure!(
                self.frames
                    .binary_search_by_key(&pts, |f| f.best_effort_timestamp)
                    .is_ok(),
                "sample clock mismatch"
            );
            frames.insert(pts, path);
        }
        ensure!(
            frames.contains_key(&self.frames[0].best_effort_timestamp)
                && frames.contains_key(&last),
            "missing first or last sample"
        );
        let extra = self.uncovered_holds(std::str::from_utf8(&changes)?, &frames, dir)?;
        if !extra.is_empty() {
            decode(source, stream, &extra, dir)?;
        }
        Ok((frames, extra))
    }

    fn uncovered_holds(
        &self,
        events: &str,
        sampled: &BTreeMap<i64, PathBuf>,
        dir: &Path,
    ) -> Result<BTreeMap<i64, PathBuf>> {
        let (num, den) = self
            .video()
            .time_base
            .split_once('/')
            .context("invalid time base")?;
        let ticks_per_second = den.parse::<f64>()? / num.parse::<f64>()?;
        ensure!(
            ticks_per_second.is_finite() && ticks_per_second > 0.0,
            "invalid time base"
        );
        let mut extra = BTreeMap::new();
        let mut lines = events.lines();
        while let Some(header) = lines.next() {
            let end: i64 = header
                .split_ascii_whitespace()
                .find_map(|field| field.strip_prefix("pts:"))
                .context("missing change timestamp")?
                .parse()?;
            let duration: f64 = lines
                .next()
                .and_then(|line| line.strip_prefix("lavfi.freezedetect.freeze_duration="))
                .context("missing hold duration")?
                .parse()?;
            ensure!(
                duration.is_finite() && duration > 0.0,
                "invalid hold duration"
            );
            let end_index = self
                .frames
                .binary_search_by_key(&end, |f| f.best_effort_timestamp)
                .map_err(|_| anyhow::anyhow!("change clock mismatch"))?;
            // FFmpeg reports durations in seconds. Snap the inferred onset to the nearest
            // displayed frame; every stored timestamp comes directly from the source clock.
            let start_tick = end.saturating_sub((duration * ticks_per_second).round() as i64);
            let prior = &self.frames[..end_index];
            let right = prior.partition_point(|f| f.best_effort_timestamp < start_tick);
            let start_index = [right.checked_sub(1), Some(right)]
                .into_iter()
                .flatten()
                .filter(|&i| i < prior.len())
                .min_by_key(|&i| prior[i].best_effort_timestamp.abs_diff(start_tick))
                .context("empty hold")?;
            let start = prior[start_index].best_effort_timestamp;
            if sampled.range(start..end).next().is_none() {
                let midpoint = start.midpoint(end);
                let count =
                    prior[start_index..].partition_point(|f| f.best_effort_timestamp <= midpoint);
                let pts = prior[start_index + count - 1].best_effort_timestamp;
                extra.insert(pts, dir.join(format!("{pts}.png")));
            }
        }
        // An unfinished hold already contains the mandatory final sample.
        Ok(extra)
    }

    pub fn pts_at(&self, milliseconds: u64) -> Result<i64> {
        let (num, den) = self
            .video()
            .time_base
            .split_once('/')
            .context("invalid stream time base")?;
        let scale = num.parse::<i64>()? as i128 * 1000;
        let den = den.parse::<i64>()? as i128;
        ensure!(scale > 0 && den > 0, "invalid stream time base");
        // Compare integer ticks, including for variable-rate and nonzero-origin media.
        let origin = i128::from(self.frames[0].best_effort_timestamp);
        let target = i128::from(milliseconds) * den;
        let end = self
            .frames
            .partition_point(|f| (i128::from(f.best_effort_timestamp) - origin) * scale <= target);
        let picture = &self.frames[end - 1];
        if end == self.frames.len()
            && (i128::from(picture.best_effort_timestamp) - origin) * scale != target
        {
            let duration = picture.duration.context("unknown final picture duration")?;
            ensure!(
                target
                    < (i128::from(picture.best_effort_timestamp) - origin + i128::from(duration))
                        * scale,
                "time is past the final picture"
            );
        }
        Ok(picture.best_effort_timestamp)
    }
}

pub fn decode(
    source: &Path,
    stream: &Video,
    frames: &BTreeMap<i64, PathBuf>,
    dir: &Path,
) -> Result<()> {
    // A long recording can have thousands of uncovered holds. Use a filter file
    // and a balanced lookup so neither command length nor expression depth grows linearly.
    fn predicate(pts: &[i64]) -> String {
        if let [only] = pts {
            return format!("eq(pts,{only})");
        }
        let (left, right) = pts.split_at(pts.len() / 2);
        format!(
            "if(lt(pts,{}),{},{})",
            right[0],
            predicate(left),
            predicate(right)
        )
    }
    ensure!(!frames.is_empty(), "no frames requested");
    let filter = dir.join("frame-selection.txt");
    let pts: Vec<_> = frames.keys().copied().collect();
    std::fs::write(
        &filter,
        format!("settb={},select='{}'", stream.time_base, predicate(&pts)),
    )?;
    execute(
        media_command("ffmpeg")
            .args(["-protocol_whitelist", "file,pipe"])
            .args(["-v", "error", "-nostdin", "-copyts", "-noautorotate", "-i"])
            .arg(source)
            .args(["-map", &format!("0:{}", stream.index), "-/filter:v"])
            .arg(&filter)
            .args([
                "-frames:v",
                &frames.len().to_string(),
                "-fps_mode",
                "passthrough",
                "-pix_fmt",
                "rgb24",
                "-start_number",
                "0",
                "-c:v",
                "png",
            ])
            .arg(dir.join("sample-%d.png")),
    )?;
    // The probe requires strictly increasing display PTS; image2 emits in that order.
    for (n, (pts, png)) in frames.iter().enumerate() {
        std::fs::rename(dir.join(format!("sample-{n}.png")), png)
            .with_context(|| format!("expected picture {pts} did not decode"))?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn supplements_only_uncovered_holds_on_the_source_clock() {
        let timeline = Timeline {
            streams: vec![Video {
                index: 1,
                time_base: "1/1000".into(),
                width: 40,
                height: 32,
            }],
            frames: [-350, -270, -140, -70, 50, 90, 235, 290, 460]
                .into_iter()
                .map(|pts| Picture {
                    best_effort_timestamp: pts,
                    duration: None,
                })
                .collect(),
        };
        let samples = [-350, 50, 460]
            .into_iter()
            .map(|t| (t, PathBuf::new()))
            .collect();
        // The first and third holds include a regular sample. The middle hold ends
        // exactly at an existing sample, which belongs to the following state.
        let events = "frame:2 pts:-140 pts_time:-0.14\nlavfi.freezedetect.freeze_duration=0.21\n\
                      frame:4 pts:50 pts_time:0.05\nlavfi.freezedetect.freeze_duration=0.19\n\
                      frame:7 pts:290 pts_time:0.29\nlavfi.freezedetect.freeze_duration=0.24\n";
        let extra = timeline
            .uncovered_holds(events, &samples, Path::new("."))
            .unwrap();
        assert_eq!(extra.keys().copied().collect::<Vec<_>>(), [-70]);
    }

    #[test]
    fn selects_display_interval_on_variable_rate_nonzero_clock() {
        let timeline: Timeline = serde_json::from_value(serde_json::json!({
            "streams": [{"index": 1, "time_base": "1/24000", "width": 720, "height": 404}],
            "frames": [
                {"best_effort_timestamp": 24000, "duration": 1001},
                {"best_effort_timestamp": 25001, "duration": 2002},
                {"best_effort_timestamp": 27003, "duration": 1001}
            ]
        }))
        .unwrap();
        assert_eq!(timeline.pts_at(0).unwrap(), 24000);
        assert_eq!(timeline.pts_at(41).unwrap(), 24000);
        assert_eq!(timeline.pts_at(42).unwrap(), 25001);
        assert_eq!(timeline.pts_at(125).unwrap(), 25001);
        assert_eq!(timeline.pts_at(166).unwrap(), 27003);
        assert!(timeline.pts_at(167).is_err());
    }
}
