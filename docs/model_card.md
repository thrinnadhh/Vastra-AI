# Model Card

> Placeholder — populated when virtual try-on model is integrated (Milestone 5).

## Intended Model

- **Name**: FASHN VTON v1.5 (pending licence verification)
- **Purpose**: Still-image 2D virtual try-on preview
- **Input**: Customer front image + garment catalogue image
- **Output**: 576×864 minimum preview image

## Limitations

- Output is a visual preview only; not used for physical fit estimation
- Quality varies with pose, lighting, and garment complexity
- Not validated for all body types or garment categories

## Privacy

- Customer images processed in private object storage
- No images logged in application logs
- Configurable retention and process-and-delete mode
