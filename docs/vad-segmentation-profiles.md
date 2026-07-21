# VAD 分段参数记录（2026-07-21）

本文档用于记录 VAD 切段策略，便于恢复与对比。

## 1. 当前运行基线（保持原行为）

- audio.chunk_duration: 1.0
- vad.max_silence_ms: 600
- vad.enforce_max_segment: true
- vad.max_segment_ms: 8000

说明：
- 该组合与之前一致，连续语音达到 8s 会强制切分。
- 这是当前默认配置，适合稳定低风险运行。

## 2. 实验策略（更偏向自然停顿）

建议实验参数（手动修改 config/config.yaml 后重启）：

- audio.chunk_duration: 0.2
- vad.max_silence_ms: 500
- vad.enforce_max_segment: false
- vad.max_segment_ms: 8000

说明：
- 关闭 max 时长强切后，分段主要依赖静音边界。
- chunk 粒度从 1.0s 降到 0.2s 后，静音判定更细，更接近自然停顿。

## 2.1 UI 运行时预设（已接入 Settings）

- Preset: Low latency
   - audio.chunk_duration: 0.2
   - vad.max_silence_ms: 350
   - vad.enforce_max_segment: true
   - vad.max_segment_ms: 5000

- Preset: Natural sentence
   - audio.chunk_duration: 0.2
   - vad.max_silence_ms: 700
   - vad.enforce_max_segment: false
   - vad.max_segment_ms: 8000

使用方式：
- 打开 Settings,点击对应 Preset 按钮,然后点击 OK 即可运行时应用。
- 以上预设仅改动 chunk duration 与 VAD 分段字段,不会改变 STT/翻译参数。

## 3. 快速恢复

恢复到当前基线：
1. 将 config/config.yaml 中以下键恢复为：
   - audio.chunk_duration: 1.0
   - vad.max_silence_ms: 600
   - vad.enforce_max_segment: true
   - vad.max_segment_ms: 8000
2. 重启应用。

或直接参考 config/config.yaml.bak 进行人工对照恢复。

## 4. 对比建议

每轮实验至少记录：
- 平均段长、最长段长
- 首段产出延迟
- 主观断句自然度（听 logs/vad_segments）
- STT 实时性（RTF）

可复用脚本：
- scripts/diagnose_pipeline.py
- tools/compare_vad_params.py
