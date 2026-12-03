use anyhow::{Context, Result, ensure};
use std::{collections::BTreeMap, env, fs, path::PathBuf, process::Command};

pub struct Runtime {
    paths: BTreeMap<String, PathBuf>,
}

impl Runtime {
    pub fn load() -> Result<Self> {
        let exe = env::current_exe()?;
        let base = exe.parent().context("missing application directory")?;
        let config = base.join("goodq.local.json");
        let mut paths = BTreeMap::new();
        if config.is_file() {
            let values: BTreeMap<String, PathBuf> = serde_json::from_slice(&fs::read(config)?)?;
            for (key, path) in values {
                ensure!(
                    matches!(
                        key.as_str(),
                        "GOODQ_OCR_PYTHON"
                            | "GOODQ_ASR_PYTHON"
                            | "GOODQ_VISION_PYTHON"
                            | "GOODQ_OCR_DET"
                            | "GOODQ_OCR_REC"
                            | "GOODQ_ASR_MODEL"
                            | "GOODQ_CLIP_MODEL"
                            | "GOODQ_CAPTION_MODEL"
                            | "GOODQ_TEXT_MODEL"
                            | "GOODQ_SOUND_MODEL"
                            | "GOODQ_OBJECT_MODEL"
                            | "GOODQ_FACE_MODEL"
                            | "GOODQ_FACE_EMBED"
                            | "GOODQ_DIAR_BIN"
                            | "GOODQ_DIAR_MODEL"
                            | "GOODQ_VOICE_MODEL"
                            | "GOODQ_VOICE_VERIFIER"
                            | "GOODQ_PDFTOTEXT"
                    ),
                    "unrecognized local path setting {key}"
                );
                if env::var_os(&key).is_none() {
                    paths.insert(key, base.join(path));
                }
            }
        }
        Ok(Self { paths })
    }

    pub fn command_env(&self, cmd: &mut Command) {
        cmd.envs(&self.paths);
    }

    pub fn ocr_python(&self) -> Result<PathBuf> {
        env::var_os("GOODQ_OCR_PYTHON")
            .map(PathBuf::from)
            .or_else(|| self.paths.get("GOODQ_OCR_PYTHON").cloned())
            .context("configure GOODQ_OCR_PYTHON for import")
    }
}
