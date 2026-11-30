use anyhow::{Context, Result, bail, ensure};
use serde::Deserialize;
use std::{path::Path, process::Command};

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

impl Timeline {
    pub fn probe(source: &Path) -> Result<Self> {
        let data = execute(
            Command::new("ffprobe")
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
    frames: &std::collections::BTreeMap<i64, std::path::PathBuf>,
    dir: &Path,
) -> Result<()> {
    let matches = frames
        .keys()
        .map(|pts| format!("eq(pts\\,{pts})"))
        .collect::<Vec<_>>()
        .join("+");
    let filter = format!("settb={},select={matches}", stream.time_base);
    execute(
        Command::new("ffmpeg")
            .args(["-v", "error", "-nostdin", "-copyts", "-noautorotate", "-i"])
            .arg(source)
            .args([
                "-map",
                &format!("0:{}", stream.index),
                "-vf",
                &filter,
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
