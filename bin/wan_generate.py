"""Run MLX-Video with the UMT5 checkpoint's BF16 precision on a 24 GB Mac."""
import mlx.core as mx
from mlx_video.models.wan_2 import generate
from mlx_video.models.wan_2.text_encoder import T5Encoder


def load_t5(model_path, config):
    # Upstream promotes 11.36 GB of T5 weights to 22.72 GB of FP32 before encoding.
    # Keep the stored weights, retaining upstream FP32 attention and softmax.
    encoder = T5Encoder(
        vocab_size=config.t5_vocab_size, dim=config.t5_dim, dim_attn=config.t5_dim_attn,
        dim_ffn=config.t5_dim_ffn, num_heads=config.t5_num_heads,
        num_layers=config.t5_num_layers, num_buckets=config.t5_num_buckets, shared_pos=False)
    encoder.load_weights(list(mx.load(str(model_path)).items()), strict=True)
    mx.eval(encoder.parameters())
    return encoder


if __name__ == '__main__':
    generate.load_t5_encoder = load_t5
    generate.main()
    # T-99 measurement: report MLX-side peak/active memory after generation.
    try:
        mx.synchronize()
        peak = mx.get_peak_memory()
        print(f"Peak MLX memory: {peak / 1e9:.2f} GB ({peak} bytes)", flush=True)
        print(f"Active MLX memory at exit: {mx.get_active_memory() / 1e9:.2f} GB ({mx.get_active_memory()} bytes)", flush=True)
    except Exception as exc:  # never turn a successful render into a failure
        print(f"peak memory report unavailable: {exc}", flush=True)
