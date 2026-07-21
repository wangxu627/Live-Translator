# Live Translator Pipeline Diagnosis

这份说明用于在不同机器上单独验证 Start 后的核心链路：

```text
系统音频 loopback -> AudioBuffer -> Silero VAD -> faster-whisper STT
```

诊断脚本路径：

```powershell
scripts\diagnose_pipeline.py
```

## 1. 准备环境

先安装依赖：

```powershell
uv sync
```

如果要使用当前推荐的英文小模型配置，需要把模型下载到项目本地目录：

```powershell
$env:HF_ENDPOINT='https://hf-mirror.com'
$env:HF_HUB_DISABLE_XET='1'
uv run hf download Systran/faster-whisper-small.en --local-dir models\faster-whisper-small.en --max-workers 1
```

当前推荐配置位于 `config\config.yaml`：

```yaml
stt:
  model: models/faster-whisper-small.en
  language: en
  compute_type: int8
  device: cpu
```

这套配置优先用于排查链路是否通畅。确认正常后，再尝试切回 GPU 或更大的模型。

## 2. 自测命令

自测会用 Windows TTS 播放一段英文，并同时抓取系统 loopback 音频：

```powershell
uv run python -u scripts\diagnose_pipeline.py --self-test --duration 5
```

如果只想验证音频抓取和 VAD，不跑 Whisper：

```powershell
uv run python -u scripts\diagnose_pipeline.py --self-test --duration 5 --skip-whisper
```

如果机器正在播放英文视频/会议音频，也可以不用 TTS，手动播放音频后运行：

```powershell
uv run python -u scripts\diagnose_pipeline.py --duration 8
```

## 3. 结果解读

脚本输出分为四段：

```text
[1/4] Audio capture
[2/4] VAD segmentation
[3/4] Whisper transcription
[4/4] Done
```

### Audio capture

关注每个 chunk 的 `rms` 和 `peak`：

```text
chunk 02: rms=0.07393 peak=0.61142 read=1.040s
```

- `rms` 长期接近 `0.00000`：基本说明没有抓到有效系统音频，检查默认播放设备、音量、是否正在播放声音。
- `read` 接近 `1.0s`：正常，因为默认每次读取 1 秒音频。

### VAD segmentation

关注 `speech=True/False` 和最终 `segments`：

```text
chunk 02: speech=True rms=0.07393 vad=0.028s
emitted segment: samples=64000 rms=0.06389
verdict: segments=1
```

- 有音频但 `segments=0`：说明 VAD 没有判定出语音，可以降低 `config\config.yaml` 里的 `vad.threshold`，或确认播放内容确实是人声。
- 第一次加载 Silero VAD 可能较慢，后续每个 chunk 的 `vad` 通常应远小于 1 秒。

### Whisper transcription

关注模型加载、转写耗时和文本：

```text
model_loaded: models/faster-whisper-small.en load=2.3s compute_type=int8
segment_audio=4.00s stt_time=3.0s rtf=0.75x
verdict: text='...'
```

- `stt_time` 小于音频时长，实时性较好。
- `stt_time` 明显大于音频时长，字幕会延迟。
- 长时间停在转写阶段，常见原因是当前 GPU/CUDA 后端不适合该模型或 compute type。先用 `device: cpu`、`compute_type: int8` 验证链路，再尝试 GPU。

## 4. 已知结论

在 GTX 1070 测试中：

- loopback 音频抓取正常。
- Silero VAD 可以产出语音片段。
- `large-v3` 和 `small` 在 CUDA 路径转写阶段异常慢或长时间不返回。
- `small.en + cpu + int8` 可以正常转写，约 4 秒音频转写耗时约 3 秒。

所以在其他机器上建议先用 `small.en + cpu + int8` 跑通链路，再逐步测试：

1. `device: cuda`
2. `compute_type: int8`
3. 更大的模型，比如 `small`、`medium`、`large-v3`
