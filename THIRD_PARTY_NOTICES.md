# Third-Party Notices

## Handwriting synthesis toolkit and pretrained checkpoint

This repository vendors a reduced subset of the upstream project:

- Upstream project: `https://github.com/X-rayLaser/pytorch-handwriting-synthesis-toolkit`
- Vendored path in this repo: `vendor/pytorch-handwriting-synthesis-toolkit`
- Included checkpoint used by this app:
  `vendor/pytorch-handwriting-synthesis-toolkit/checkpoints/Epoch_52/model.pt`

### License basis

The vendored upstream project includes an MIT license in
[`vendor/pytorch-handwriting-synthesis-toolkit/LICENSE`](vendor/pytorch-handwriting-synthesis-toolkit/LICENSE).
Its upstream README also states that the repository includes "pre-trained
models" stored under `checkpoints/` and `ucheckpoints/`, and the `Epoch_52`
checkpoint is distributed as part of that public repository.

Based on that upstream distribution model and the absence of a separate
checkpoint-specific license file or restriction in the vendored source, this
repo currently treats redistribution of the included `Epoch_52/model.pt`
checkpoint as covered by the same upstream MIT-licensed repository
distribution.

### Attribution

- Copyright (c) 2021 Evgenii Dolotov
- License: MIT
