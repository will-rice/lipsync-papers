---
identifier: arxiv:2409.00481v5
title: "DCIM-AVSR : Efficient Audio-Visual Speech Recognition via Dual Conformer Interaction Module"
authors:
  - Xinyu Wang
  - Haotian Jiang
  - Haolin Huang
  - Yu Fang
  - Mengjie Xu
  - Qian Wang
published: "2024-08-31T15:26:57+00:00"
url: https://arxiv.org/abs/2409.00481v5
source: arxiv
doi: null
arxiv_id: 2409.00481v5
categories:
  - cs.SD
  - eess.AS
---

# DCIM-AVSR:Efficient Audio-Visual Speech Recognition via Dual Conformer Interaction Module

Xinyu Wang¹, Haotian Jiang¹, Haolin Huang¹, Yu Fang¹, Mengjie Xu¹, Qian
Wang^(1∗) Affiliation: ¹School of Biomedical Engineering & State Key
Laboratory of Advanced Medical Materials and Devices  
ShanghaiTech University, Shanghai, China

###### Abstract

Speech recognition is the technology that enables machines to interpret
and process human speech, converting spoken language into text or
commands. This technology is essential for applications such as virtual
assistants, transcription services, and communication tools. The
Audio-Visual Speech Recognition (AVSR) model enhances traditional speech
recognition, particularly in noisy environments, by incorporating visual
modalities like lip movements and facial expressions. While traditional
AVSR models trained on large-scale datasets with numerous parameters can
achieve remarkable accuracy, often surpassing human performance, they
also come with high training costs and deployment challenges. To address
these issues, we introduce an efficient AVSR model that reduces the
number of parameters through the integration of a Dual Conformer
Interaction Module (DCIM). In addition, we propose a pre-training method
that optimizes model performance by fine-tuning. Unlike conventional
models that require the system to independently learn the hierarchical
relationship between audio and visual modalities, our approach
incorporates this distinction directly into the model architecture. This
design enhances both efficiency and performance, resulting in a more
practical and effective solution for AVSR tasks.

###### Index Terms: 

AVSR, Cross-Modal Adapter, Primary/Auxiliary Modal, Training strategies

^(†)^(†)footnotetext: $`\ast`$ wangqian2@shanghaitech.edu.cn

## I Introduction

In recent years, automatic speech recognition (ASR) \[1, 2, 3, 4, 5, 6,
7\] has rapidly advanced, driven by deep learning and end-to-end neural
approaches. However, ASR remains challenging in complex acoustic
environments, such as overlapping speech, noise, and reverberation. To
address this, researchers are increasingly incorporating visual
features, like lip movements and facial expressions \[8, 9\], into ASR
models. This integration, known as audio-visual speech recognition
(AVSR) \[10\], helps reduce the impact of distorted speech signals.

Recent AVSR works have introduced various methods to enhance recognition
ability \[11, 12, 13, 14, 15\]. For example, Auto-AVSR \[12\] used 12
layers of Conformer \[16\] for processing both visual and audio data. In
contrast, Fast Conformer \[11\] used 18 layers, with the first 10
focused separately on visual and audio processing and the final 8 layers
acting as a combined decoder. LP Conformer \[13\] emphasized the visual
front-end, exploring different visual architectures. While these
approaches achieve state-of-the-art results, they require significant
training resources.

Computational efficiency is crucial in AVSR research but is often
overshadowed by the focus on performance improvements. Many end-to-end
AVSR models use an audio-visual bi-encoder framework, which demands
large datasets and complex models. To solve this problem, some
researchers are beginning to explore more efficient AVSR approaches.
HOURGLASS-AVSR \[17\] proposed an hourglass AVSR model that reduces
computational complexity by shortening the time dimension of
intermediate features and performing multi-modal alignment, thereby
achieving both high efficiency and performance. MLCA-AVSR \[18\]
proposed a multi-layer cross-attention fusion module to achieve more
efficient fusion which by fusing different intermediate layers, each
modality learns complementary contextual information from the others.
And Burchi et al. introduced the AVEC model \[19\]. This model uses
Efficient Conformer blocks \[20\] to reduce parameters while preserving
learning capacity by incorporating the Inter-CTC module. However, like
many AVSR models, AVEC directly concatenates audio and visual features,
which forces the model to learn the hierarchical relationship between
these modalities, unintentionally increasing its learning burden.

Inspired by the above models, we propose a novel asymmetric architecture
that prioritizes the audio modality while treating the visual modality
as supplementary for the efficient AVSR. This design allows for more
efficient integration of multi-modal information. Our primary
contribution is the introduction of a new AVSR model architecture that
uses only a small amount of the Conformer modules to extract visual
features and fully integrate them into the audio features. Central to
this architecture is the Dual Conformer Interaction Module (DCIM), which
significantly enhances cross-modal information exchange between audio
and visual inputs. Additionally, we developed a pre-training method that
further improves performance. We use Inter-CTC loss \[21\] in the DCIM
module to restrict the learning process of features. Our model achieves
a 14% relative reduction in parameters while a 13% relative reduction in
Word Error Rate (WER) compared to the baselines on LRS2 \[22\] and
LRS3 \[23\]. We conducted an ablation study to demonstrate the
effectiveness of each module we introduced. The impact of our work lies
in its potential to set a new standard for efficient AVSR models,
offering a promising direction for future research in this domain.

![](arxiv-2409-00481v5--cfbcbeb466ef.figures/figure-1.webp)

Fig. 1: The overall architecture of the DCIM-AVSR (Dual-Mode Conformer
Interaction Model for Audio-Visual Speech Recognition) and the adapter
module illustrates the mechanism and flow of cross-modal information
interaction.

## II METHOD

### II-A Overall Architecture

As shown in Fig.1, our model is composed of five main components: the
visual front-end, the audio front-end, the visual back-end, the audio
back-end and the Dual Conformer Interaction Module(DCIM). The visual
front-end consists of a 3D convolutional layer followed by four layers
of 2D ResNet-18 \[24\] and a Global Average Pooling layer. The audio
front-end converts the audio into a Mel-spectrogram, which is then
processed through 2D convolutional layers. The audio and visual back-end
are comprised of multiple layers of Conformer blocks. To enhance the
model’s efficiency, we design the audio and visual layers
asymmetrically, with one stage for visual and three stages for audio.
The first audio stage uses 5 Efficient Conformer\[20\], while the
remaining two stages use the 5 and 4 layers standard Conformer\[16\].
The middle audio stage and the visual stage form the Dual Conformer
Interaction Module (DCIM), facilitating information exchange between the
two modalities. Visual back-end consists of 5 layers of Conformer
modules, and to maintain model performance, the features from each layer
of the visual modality are integrated with the audio modality through
the DCIM module. Finally, the output of the visual back-end is filtered
through an adapter and added to the audio features as supplementary
information. The final output of the audio branch is used as the final
result of the AVSR model. Specifically, our training strategies are
detailed in II-D.

The above design ensures that the model pays more attention on how to
learn the characteristics of the main modality and compensates for the
information of the main modality with auxiliary modality. In other
words, it’s a more efficient strategy that reduces redundant computing.
We will demonstrate this in experiments.

### II-B Dual Conformer Interaction Module

The Dual Conformer Interaction Module is designed for distribute the
fusion task between audio and visual to each DCIM, facilitating
efficient cross-modal information exchange. As shown in the Fig.1, the
Dual Conformer Interaction Module proposed in this paper consists of two
Conformer modules and two adapter modules. The two Conformer are from
the back-end of visual and audio respectively. And adapter modules are
inserted at various points within the Conformer’ structure. We use the
output of the second adapter in even DCIM layers to calculate Inter-CTC
loss \[21\].

The output to the _i_-th DCIM can be described as,

```math
(x_{v}^{i+1},x_{a}^{i+1})=\mathit{F^{i}}(x_{v}^{i},x_{a}^{i})\quad i=1,2,3,\cdots,N \tag{1}
```

where $`\mathit{F^{i}}`$ represents the $`\mathit{i}`$-th DCIM module,
and $`\mathit{x^{i}}`$ represents the _i_-th layer’s input of the
corresponding modality.

### II-C Adapter in DCIM

![](arxiv-2409-00481v5--cfbcbeb466ef.figures/figure-2.webp)

Fig. 2: The detailed comparison of the different variants of adapter,
focusing on their functionality.

In previous work \[25, 18, 26\], various cross-modal fusion modules were
proposed, with Cross-modal Attention(CA) \[25\] being the most common.
It functions by exchanging the K and V matrices of the two modalities’
attention module. But the audio signal changes rapidly, whereas lip
movements in the video are relatively slow and smooth. As a result, the
features may still differ at each point in time. This discrepancy
increases the burden on the cross-attention module, which must not only
learn the recognition task for each modality but also manage the balance
of feature relations between modalities, making it an inefficient fusion
method.

In order to solve the above problems, inspired by Bi-directional
Adapter \[27\], we propose a kind of efficient adapter that suitable for
Conformer architecture. By introducing a specialized adapter module
between the two modalities, the learning process is divided into two
parts. The Conformer focuses solely on processing the features of each
modality individually, while the adapter layer learns to selectively
enhance or suppress certain features before feeding them back to both
modalities. This approach enables more efficient cross-modal
interactions and improves overall performance. The specific architecture
of adapter is shown in the Fig.1.

The adapter consists of three linear projection layers. First, the input
visual or audio features are reduced in dimension and processed through
a linear projection layer. These features are then projected back to
their original dimension and used as informational features for the
respective modality.

We add two adapter modules to the DICM module. In Conformer\[16\], the
Self-Attention and Convolution modules play crucial roles:
Self-Attention captures global dependencies within a sequence, while
Convolution captures local dependencies. The combination of these two
mechanisms makes Conformer one of the most powerful backbone in the
field of speech processing. And we took a deeper look into the two
modules. Based on the functions of the Self-Attention and Convolution
modules, we added adapter modules at the corresponding locations.
Through two adapter modules, global and local information from different
modalities can interact and merge more effectively. This design enhances
the model’s ability to learn subtle dependencies between the two
modalities, thereby improving overall performance.

The proposed adapter serves two primary functions within the model as
show in Fig.2(e): information completion and purification. Purification
involves transmitting information within a modality. This allows the
model to consistently learn valuable feature information. Completion
refers to processing features from different modalities through the
adapter, which enrich the information within each modality. Functions of
the adapter can be described as,

```math
\displaystyle I_{m}^{{}^{\prime}}=Ada(X_{m}) \displaystyle+Attention(X_{m})+Ada(X_{\widetilde{m}}), \tag{2}
```

```math
\displaystyle X_{m} \displaystyle=Norm(FFM(x_{m}))
```

```math
\displaystyle I_{m}^{{}^{\prime\prime}}=Ada(I_{m}^{{}^{\prime}})+FFM(Conv(I_{m}^{{}^{\prime}}))+Ada(I_{\widetilde{m}}^{{}^{\prime}}) \tag{3}
```

where $`\mathit{I}`$ is the intermediate feature after the adapter
module. And $`\mathit{m}`$ represents either modality,
$`\mathit{\widetilde{m}}`$ represents the other modality.
$`\mathit{FFM}`$, $`\mathit{Conv}`$ and $`\mathit{Norm}`$ stand for
feed-forward module, self-attention module and norm in Conformer block.

This dual-modal adapter enables more efficient fusion of audio and
visual modalities, allowing the model to learn information from both
modalities in each DCIM and thereby improving the model’s representation
capability.

### II-D Training strategy

We divide the training into three stages: ASR pre-training, VSR
pre-training, and AVSR fine-tuning. The pre-training used here is not
generalized unsupervised training but is intended to improve the model’s
ability to initialize feature extraction weights. First, the ASR and VSR
models are trained separately, with both models having the same number
of layers as the final AVSR model. It is important to note that the
training here is not expected to produce optimal results; rather, the
purpose of pre-training is to enable the model to learn how to extract
features from the raw data. The resulting weights of the audio and
visual branches are then used to initialize the AVSR model.

## III Experiments

### III-A Datasets and Pre-processing

We utilized three public datasets: LRW (Lip Reading in the Wild) \[28\],
LRS2 (Lip Reading Sentences 2) \[22\] and LRS3 (Lip Reading Sentences
3) \[23\]. The LRW dataset was used for pre-training the visual
front-end, while LRS2 and LRS3 served as the training and test sets for
our model. For visual data, we followed the method outlined in previous
work \[29\] by cropping the lip region to a size of 96×96 pixels,
converting it to grayscale, and normalizing it. During training, we
applied data augmentation techniques such as random cropping, flipping,
and rotation. For audio data, we first converted it into a
Mel-spectrogram and then applied SpecAugment \[30\] for data
augmentation.

### III-B Implementation Details

Our model is divided into three components: ASR, VSR, and AVSR.
Experiments were conducted on an A100 GPU, with the parameter counts for
the ASR, VSR, and AVSR models being 22M, 29M, and 53M, respectively. The
audio branch has dimensions \[180, 256, 360\], changing every five
layers, while the visual branch has dimensions \[256, 360\]. All
branches use 4 attention heads, a kernel size of 15, and a vocabulary
size of 256. The adapters used in the DCIM have dimensions \[256, 180,
256\] when Conformer-dim=256 and \[360, 256, 360\] when
Conformer-dim=360.

For the VSR model, we first pre-trained a visual front-end using the LRW
dataset \[28\] and then trained a 5-layers VSR model based on this
visual front-end. All three models utilized the Adam optimizer with a
warmup learning rate scheduler. The ASR model was trained for 100 epochs
with a batch size of 64, the VSR model for 30 epochs with a batch size
of 32, and after pre-training the ASR and VSR models, the AVSR model was
trained for 20 epochs with a batch size of 32. Additionally, we trained
the AVSR model directly for 80 epochs with the same architecture and
batch size. In terms of training efficiency, ASR/VSR pre-training
followed by AVSR parameter-efficient tuning significantly reduces
training costs. And we used a language model for decoding: a GPT-small
model trained on LibriSpeech and fine-tuned on LRS2 and LRS3.

## IV Result and Analysis

### IV-A Comparison to the state-of-the-art

We trained the DCIM-AVSR model both from scratch and using the
pre-training approach. And to demonstrate the efficiency of our models,
we compare them with the AVEC \[19\] model, which has achieved
state-of-the-art results on LRW \[28\], LRS2 \[22\] and LRS3 \[23\]
(without using additional datasets). As shown in the Table I, both
methods yield improved results. Furthermore, to verify the effectiveness
of the DCIM module, we integrated it into the AVEC model, which also
outperformed the baseline. At the same time, we also added the CA \[25\]
module to AVEC as a contrast. Experiments show that the CA module does
not bring significant performance improvement compared to the DICM we
proposed. Meanwhile, the asymmetric model architecture and the training
method based on DICM have achieved impressive performance.

Additionally, compared to other AVSR models. For example, while the
AV-Hubert large model uses 325M parameters to achieve a WER of 1.4% on
LRS3, our model achieves a comparable WER with only 53M parameters. Our
efficient DCIM-AVSR model requires far fewer parameters and
computational resources than other existing AVSR models. Although there
may be a slight gap in performance, it can still operate effectively in
resource-constrained environments due to its significant reduction in
parameter count and training data requirements.

|                       |        |                 |      |      |
| --------------------- | ------ | --------------- | ---- | ---- |
| Method                | Params | Datasets(hours) | LRS2 | LRS3 |
| AV-Hubert large\[14\] | 325M   | 2192            | /    | 1.4  |
| BAVen\[31\]           | 328M   | 1759            | /    | 1.4  |
| Auto-AVSR\[12\]       | 425M   | 3448            | 1.5  | 0.9  |
| LP Conformer\[13\]    | 570M   | 100k            | /    | 0.9  |
| AV-Hubert base \[14\] | 103M   | 2192            | /    | 1.8  |
| AVEC \[19\]           | 61M    | 818             | 2.31 | 1.82 |
|    +CA \[25\]         | 61M    | 818             | 2.37 | 1.74 |
|    +DCIM              | 62M    | 818             | 2.15 | 1.70 |
| Ours                  | 53M    | 818             | 2.04 | 1.68 |
|    +Pre-training      | 53M    | 818             | 1.95 | 1.62 |

TABLE I: Comparison of WER(%) on LRS2/LRS3 with other AVSR models

### IV-B Effect of Noise robustness

Robustness in complex situations is crucial for AVSR models. To test
this, we introduced white noise from the Noisex-92 \[32\] dataset. We
compare an audio-only model with our audio-visual (AV) model. The noise
has SNR in \[-5, 0, 5, 10, 15, 20\]. As shown in Fig.3, our model has
superior robustness across various acoustic environments.

![](arxiv-2409-00481v5--cfbcbeb466ef.figures/figure-3.webp)

Fig. 3: WER (%) Comparison on LRS2/LRS3 Under Various Conditions.

### IV-C Ablation study

To further demonstrate the advantages of the DCIM module, we analyze its
construction under various configurations. As shown in Table II, all
experiments were conducted using consistent settings as III-B. The DCIM
module processes features from both audio and visual modalities for
completion and purification, which significantly enhances performance.
Our experiments reveal that processing features from only one modality
(as shown in Fig.2(a)(b)) leads to poorer performance. This reduction in
performance occurs because one-way processing limits the model’s ability
to learn from both modalities, diminishing its effectiveness in
extracting common features’ essential for accurate recognition.
Additionally, we verify the importance of both modal information
completion and purification(as shown in Fig.2(c)(d)) within DCIM. When
the model performs only purification, the WER increases to 2.46% and
1.87% on LRS2 and LRS3, respectively. This is because visual information
is integrated with audio features only at the final layer, which neither
reduces the learning cost nor improves model performance. Furthermore,
we explored the impact of the number of DCIM layers on model
performance. Comparing the use of DCIM in only the last two layers
versus all five layers showed that incorporating all five layers yields
better performance. This indicates that increasing the number of DCIM
layers contributes to enhanced accuracy.

|        |            |              |            |      |      |
| ------ | ---------- | ------------ | ---------- | ---- | ---- |
| Type   | All Layers | Purification | Completion | LRS2 | LRS3 |
| V to A | ✓          | ✓            | ✓          | 2.19 | 1.70 |
| A to V | ✓          | ✓            | ✓          | 2.12 | 1.73 |
| Dual   | ✗          | ✓            | ✓          | 2.21 | 1.75 |
| Dual   | ✓          | ✗            | ✓          | 2.05 | 1.66 |
| Dual   | ✓          | ✓            | ✗          | 2.46 | 1.87 |
| Dual   | ✓          | ✓            | ✓          | 1.95 | 1.62 |

TABLE II: Results (WER %) of DCIM with different structures.

## V Conclusion

In this paper, we introduce an asymmetric DCIM-AVSR model, where the
visual modality serves as the auxiliary modality and the audio modality
as the primary modality. We also propose a Dual Conformer Interaction
Module (DCIM) to enhance multi-modal interaction. The model distributes
the information fusion process across each DCIM module. Additionally, we
introduce a pre-training strategy that maximizes the benefits of the
pre-trained model, reducing learning and training costs while improving
performance. Our experiments show that the DCIM-AVSR model achieves
better performance compared to conventional AVSR models with great
robustness.

## References

- \[1\] Z. Yao, D. Wu, X. Wang, B. Zhang, F. Yu, C. Yang, Z. Peng,
  X. Chen, L. Xie, and X. Lei, “WeNet: Production Oriented Streaming and
  Non-Streaming End-to-End Speech Recognition Toolkit,” in Proc.
  Interspeech 2021, pp. 4054–4058, 2021.
- \[2\] A. Baevski, Y. Zhou, A. Mohamed, and M. Auli, “wav2vec 2.0: A
  framework for self-supervised learning of speech representations,”
  Advances in neural information processing systems, vol. 33,
  pp. 12449–12460, 2020.
- \[3\] A. Radford, J. W. Kim, T. Xu, G. Brockman, C. McLeavey, and
  I. Sutskever, “Robust speech recognition via large-scale weak
  supervision,” in International conference on machine learning,
  pp. 28492–28518, PMLR, 2023.
- \[4\] D. Ng, Y. Xiao, J. Q. Yip, Z. Yang, B. Tian, Q. Fu, E. S. Chng,
  and B. Ma, “Small Footprint Multi-channel Network for Keyword Spotting
  with Centroid Based Awareness,” in Proc. INTERSPEECH 2023,
  pp. 296–300, 2023.
- \[5\] Y. Xiao, N. Hou, and E. S. Chng, “Rainbow Keywords: Efficient
  Incremental Learning for Online Spoken Keyword Spotting,” in Proc.
  Interspeech 2022, pp. 3764–3768, 2022.
- \[6\] Y. Xiao and R. K. Das, “WildDESED: An LLM-Powered Dataset for
  Wild Domestic Environment Sound Event Detection System,” in Proc. the
  Detection and Classification of Acoustic Scenes and Events Workshop
  (DCASE), 2024.
- \[7\] Y. Xiao and R. K. Das, “Dual Knowledge Distillation for
  Efficient Sound Event Detection,” in International Conference on
  Acoustics, Speech and Signal Processing (ICASSP), IEEE, 2024.
- \[8\] J. H. Yeo, M. Kim, S. Watanabe, and Y. M. Ro, “Visual speech
  recognition for languages with limited labeled data using automatic
  labels from whisper,” in ICASSP 2024-2024 IEEE International
  Conference on Acoustics, Speech and Signal Processing (ICASSP),
  pp. 10471–10475, IEEE, 2024.
- \[9\] M. Kim, J. Hong, S. J. Park, and Y. M. Ro, “Cromm-vsr:
  Cross-modal memory augmented visual speech recognition,” IEEE
  Transactions on Multimedia, vol. 24, pp. 4342–4355, 2021.
- \[10\] L. Xia, G. Chen, X. Xu, J. Cui, and Y. Gao, “Audiovisual speech
  recognition: A review and forecast,” International Journal of Advanced
  Robotic Systems, vol. 17, no. 6, p. 1729881420976082, 2020.
- \[11\] M. Burchi, K. C. Puvvada, J. Balam, B. Ginsburg, and
  R. Timofte, “Multilingual audio-visual speech recognition with hybrid
  ctc/rnn-t fast conformer,” in ICASSP 2024-2024 IEEE International
  Conference on Acoustics, Speech and Signal Processing (ICASSP),
  pp. 10211–10215, IEEE, 2024.
- \[12\] P. Ma, A. Haliassos, A. Fernandez-Lopez, H. Chen, S. Petridis,
  and M. Pantic, “Auto-avsr: Audio-visual speech recognition with
  automatic labels,” in ICASSP 2023-2023 IEEE International Conference
  on Acoustics, Speech and Signal Processing (ICASSP), pp. 1–5,
  IEEE, 2023.
- \[13\] O. Chang, H. Liao, D. Serdyuk, A. Shahy, and O. Siohan,
  “Conformer is all you need for visual speech recognition,” in ICASSP
  2024-2024 IEEE International Conference on Acoustics, Speech and
  Signal Processing (ICASSP), pp. 10136–10140, IEEE, 2024.
- \[14\] B. Shi, W. Hsu, K. Lakhotia, and A. Mohamed, “Learning
  audio-visual speech representation by masked multimodal cluster
  prediction,” in The Tenth International Conference on Learning
  Representations, ICLR 2022, Virtual Event, April 25-29, 2022,
  OpenReview.net, 2022.
- \[15\] B. Shi, W.-N. Hsu, and A. Mohamed, “Robust Self-Supervised
  Audio-Visual Speech Recognition,” in Proc. Interspeech 2022,
  pp. 2118–2122, 2022.
- \[16\] A. Gulati, J. Qin, C.-C. Chiu, N. Parmar, Y. Zhang, J. Yu,
  W. Han, S. Wang, Z. Zhang, Y. Wu, and R. Pang, “Conformer:
  Convolution-augmented Transformer for Speech Recognition,” in Proc.
  Interspeech 2020, pp. 5036–5040, 2020.
- \[17\] F. Yu, H. Wang, Z. Ma, and S. Zhang, “Hourglass-avsr: Down-up
  sampling-based computational efficiency model for audio-visual speech
  recognition,” in ICASSP 2024-2024 IEEE International Conference on
  Acoustics, Speech and Signal Processing (ICASSP), pp. 7940–7944,
  IEEE, 2024.
- \[18\] H. Wang, P. Guo, P. Zhou, and L. Xie, “Mlca-avsr: Multi-layer
  cross attention fusion based audio-visual speech recognition,” in
  ICASSP 2024-2024 IEEE International Conference on Acoustics, Speech
  and Signal Processing (ICASSP), pp. 8150–8154, IEEE, 2024.
- \[19\] M. Burchi and R. Timofte, “Audio-visual efficient conformer for
  robust speech recognition,” in Proceedings of the IEEE/CVF Winter
  Conference on Applications of Computer Vision, pp. 2258–2267, 2023.
- \[20\] M. Burchi and V. Vielzeuf, “Efficient conformer: Progressive
  downsampling and grouped attention for automatic speech recognition,”
  in 2021 IEEE Automatic Speech Recognition and Understanding Workshop
  (ASRU), pp. 8–15, IEEE, 2021.
- \[21\] J. Lee and S. Watanabe, “Intermediate loss regularization for
  ctc-based speech recognition,” in ICASSP 2021 - 2021 IEEE
  International Conference on Acoustics, Speech and Signal Processing
  (ICASSP), pp. 6224–6228, 2021.
- \[22\] T. Afouras, J. S. Chung, A. Senior, O. Vinyals, and
  A. Zisserman, “Deep audio-visual speech recognition,” in
  arXiv:1809.02108, 2018.
- \[23\] T. Afouras, J. S. Chung, and A. Zisserman, “Lrs3-ted: a
  large-scale dataset for visual speech recognition,” arXiv preprint
  arXiv:1809.00496, 2018.
- \[24\] K. He, X. Zhang, S. Ren, and J. Sun, “Deep residual learning
  for image recognition,” in Proceedings of the IEEE conference on
  computer vision and pattern recognition, pp. 770–778, 2016.
- \[25\] P. Guo, H. Wang, B. Mu, A. Zhang, and P. Chen, “The npu-aslp
  system for audio-visual speech recognition in misp 2022 challenge,” in
  ICASSP 2023-2023 IEEE International Conference on Acoustics, Speech
  and Signal Processing (ICASSP), pp. 1–2, IEEE, 2023.
- \[26\] D. Berghi, P. Wu, J. Zhao, W. Wang, and P. J. Jackson, “Fusion
  of audio and visual embeddings for sound event localization and
  detection,” in ICASSP 2024-2024 IEEE International Conference on
  Acoustics, Speech and Signal Processing (ICASSP), pp. 8816–8820,
  IEEE, 2024.
- \[27\] B. Cao, J. Guo, P. Zhu, and Q. Hu, “Bi-directional adapter for
  multimodal tracking,” in Proceedings of the AAAI Conference on
  Artificial Intelligence, pp. 927–935, 2024.
- \[28\] J. S. Chung and A. Zisserman, “Lip reading in the wild,” in
  Computer Vision–ACCV 2016: 13th Asian Conference on Computer Vision,
  Taipei, Taiwan, November 20-24, 2016, Revised Selected Papers, Part II
  13, pp. 87–103, Springer, 2017.
- \[29\] P. Ma, S. Petridis, and M. Pantic, “End-to-end audio-visual
  speech recognition with conformers,” in ICASSP 2021-2021 IEEE
  International Conference on Acoustics, Speech and Signal Processing
  (ICASSP), pp. 7613–7617, IEEE, 2021.
- \[30\] D. S. Park, Y. Zhang, C.-C. Chiu, Y. Chen, B. Li, W. Chan,
  Q. V. Le, and Y. Wu, “Specaugment on large scale datasets,” in ICASSP
  2020-2020 IEEE International Conference on Acoustics, Speech and
  Signal Processing (ICASSP), pp. 6879–6883, IEEE, 2020.
- \[31\] A. Haliassos, P. Ma, R. Mira, S. Petridis, and M. Pantic,
  “Jointly learning visual and auditory speech representations from raw
  data,” in The Eleventh International Conference on Learning
  Representations, 2023.
- \[32\] A. Varga and H. J. Steeneken, “Assessment for automatic speech
  recognition: Ii. noisex-92: A database and an experiment to study the
  effect of additive noise on speech recognition systems,” Speech
  Communication, vol. 12, no. 3, pp. 247–251, 1993.
