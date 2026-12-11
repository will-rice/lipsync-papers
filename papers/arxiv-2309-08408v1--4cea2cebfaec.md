---
identifier: arxiv:2309.08408v1
title: Audio-Visual Active Speaker Extraction for Sparsely Overlapped Multi-talker Speech
authors:
  - Junjie Li
  - Ruijie Tao
  - Zexu Pan
  - Meng Ge
  - Shuai Wang
  - Haizhou Li
published: "2023-09-15T14:10:46+00:00"
url: https://arxiv.org/abs/2309.08408v1
source: arxiv
doi: null
arxiv_id: 2309.08408v1
categories:
  - cs.SD
  - eess.AS
---

# Audio-Visual Active Speaker Extraction for Sparsely Overlapped Multi-talker Speech

Junjie Li    Ruijie Tao    Zexu Pan    Meng Ge    Shuai Wang    Haizhou
Li

###### Abstract

Target speaker extraction aims to extract the speech of a specific
speaker from a multi-talker mixture as specified by an auxiliary
reference. Most studies focus on the scenario where the target speech is
highly overlapped with the interfering speech. However, this scenario
only accounts for a small percentage of real-world conversations. In
this paper, we aim at the sparsely overlapped scenarios in which the
auxiliary reference needs to perform two tasks simultaneously: detect
the activity of the target speaker and disentangle the active speech
from any interfering speech. We propose an audio-visual speaker
extraction model named ActiveExtract, which leverages speaking activity
from audio-visual active speaker detection (ASD). The ASD directly
provides the frame-level activity of the target speaker, while its
intermediate feature representation is trained to discriminate
speech-lip synchronization that could be used for speaker
disentanglement. Experimental results show our model outperforms
baselines across various overlapping ratios, achieving an average
improvement of more than 4 dB in terms of SI-SNR.

###### Index Terms: 

audio-visual, sparsely overlapped speech, target speaker extraction,
active speaker detection

^(†)^(†)address: ¹ Shenzhen Research Institute of Big Data, Shenzhen,
China  
² The Chinese University of Hong Kong, Shenzhen (CUHK-Shenzhen), China  
³ Department of Electrical and Computer Engineering, National University
of Singapore, Singapore

## 1 Introduction

At a cocktail party \[1\], humans possess the remarkable ability to
focus their attention on a specific person’s speech while ignoring
others, also known as selective auditory attention \[2\]. To build an
automated system equipped with similar capability, Target Speaker
Extraction (TSE) is introduced \[3\]. TSE aims to extract the target
speech from a mixture of multiple speakers by utilizing an auxiliary
reference, such as a reference speech signal to explore the voice
signature cue, or the visual recording to explore the speech-lip
synchronization cue.

Previous TSE works, such as SpeakerBeam \[4\], SpEx \[5\], and SpEx+
\[6\], primarily focus on instances of highly overlapped speech, which
has an overlapping ratio of nearly 100%. However, in real-world
situations, speakers do not continuously talk without interruptions.
Instead, they pause intermittently while others speak, resulting in
sparsely overlapped speech. For instance, the overlapping ratio can be
less than 20% in meetings \[7\].

For the sparsely overlapped speech scenarios, the auxiliary reference in
TSE needs to perform two tasks \[8, 9\]: a) detecting the activity of
the target speaker, where the network learns to output a silence signal
when the target speaker is inactive and a speech signal when the target
speaker is active, and b) disentangling the speech of the target speaker
from any interfering speakers when both are active. Based on that,
recent studies \[8, 9, 10\] have proposed to incorporate Voice Activity
Detection (VAD) or personalized VAD to extract speaking activity as
auxiliary information for guiding speech separation. However, the
extraction performance is highly affected by the hard labels (0 or 1)
from the VAD output.

![](arxiv-2309-08408v1--4cea2cebfaec.figures/figure-1.svg)

Figure 1: An illustration of real-world speech clips, which can be
categorized as Target Absent (TA) and Target Present (TP) at the
utterance level. Another finer categorization is according to the status
of the target and interference speakers \[11\] at the segmental level:
target Quiet and interference Speaking (QS), target Speaking and
interference Speaking (SS), target Speaking and interference Quiet (SQ),
target Quiet and interference Quiet (QQ).

Accounting on the robustness of visual cues against acoustic noise, the
use of visual cues in TSE outperforms audio cues for sparsely overlapped
speech signals \[11\]. Visual cues, particularly lip movements, provide
a high-level discriminative cue for distinguishing speech from
non-speech signals for the target speaker \[12\]. Additionally, they
offer temporal synchronization information between speech and lip
movements \[13, 14\]. USEV \[11\] proposes a weighted scenario-aware
loss to tackle sparsely overlapped speech with visual cues as the
auxiliary reference. However, it requires knowledge of the start and end
times of speech, and manually assigning weights to each scenario loss
may result in sub-optimal outcomes. Alternatively, Xiong \[15\] proposes
to jointly train ASD and speech enhancement in parallel, yielding
improvements in both tasks. Nevertheless, this approach still struggles
to handle the target-absent scenario as the SI-SNR loss used is
undefined here.

![](arxiv-2309-08408v1--4cea2cebfaec.figures/figure-2.webp)

Figure 2: An overview of ActiveExtract, which consists of an ASD module
and a TSE module. $`P_{v}`$ denotes attention visual feature and
$`P_{av}`$ denotes speaking activity feature. $`\otimes`$ denotes
element-wise multiplication and $`\ominus`$ denotes concatenation over
the feature channel dimension.

While the use of visual cues has proven to be highly effective, there is
still room for improvement in sparsely overlapped speech scenarios. This
is because prior visual frontends are primarily pretrained from
lipreading \[16, 17, 18, 19\], which only consider active lip shapes and
do not account for inactive speaker cases. Therefore, these pretrained
models do not explicitly provide any cues related to speaking activity.
In this paper, we present an audio-visual speaker extraction model named
ActiveExtract, to utilize audio-visual active speaker detection
pretraining instead of lipreading pretraining. The audio-visual ASD
pretraining utilizes the speech-lip temporal synchronization to detect
the on-screen speaking activity at the frame level, thus, directly
providing the activity of the target speaker, while its intermediate
feature representation contains the speech-lip synchronization cue that
could be used for speaker disentanglement. Thus, the use of the ASD
feature eases the efforts in detecting speaker activities, better
catering to the sparsely overlapped speech scenarios.

## 2 Method

### 2.1 Sparsely overlapped speech

In this paper, the speech mixture only involves speech signals from two
speakers, without any additional noise or reverberation. For the TSE
task, the target speaker can be either absent or present in a speech
mixture. In general, Target Absent (TA) refers to a scenario where the
target speaker keeps quiet throughout the conversion, while Target
Present (TP) indicates that the target speech is present in the mixture,
as shown in Fig 1. According to different combination modes of target
and interference speech, the speech mixture also can be categorized into
four scenarios \[11, 20\]: QQ, SQ, QS and SS. QQ denotes a scenario
where both target and interference speakers are Quiet. SQ denotes a
scenario of Speaking target speaker and Quiet interference speaker. QS
denotes Quiet target speaker and Speaking interference speaker. SS
denotes both target and interference speakers are Quiet.

### 2.2 Target speaker extraction

Target speaker extraction aims to extract target speech from a
multi-talker speech mixture by utilizing auxiliary information, such as
pre-enrolled utterances of the target speaker \[21, 5, 6, 4\] or visual
frames of the target speaker \[19, 14, 11, 13, 16\]. To solve sparsely
overlapped speech, in our approach, we utilize the intermediate features
extracted from ASD as the auxiliary information. These features capture
the temporal synchronization between lip movements and speech, which can
be used to detect speaking activity and extract the target speech.

The TSE module consists of an Audio Encoder, a Separator and an Audio
Decoder, as shown in Fig 2. Audio Encoder employs 1D convolution on
mixture waveform $`y`$ to extract feature of mixture $`h^{\prime}`$. The
separator incorporates mixture feature $`h^{\prime}`$ and auxiliary
reference feature $`v`$ to model the correlation between different
modalities and predict mask $`m`$. The Audio Decoder then recovers
target speech $`\hat{s}`$ from the element-wise multiplied feature
$`h^{{}^{\prime\prime}}\text{=}m\otimes h^{\prime}`$. In Section 4, we
will explore the use of DPRNN \[22\] and AV-sepformer \[19\] as the
separator backbone for extracting the target speech.

|            |             |          |                                            |            |             |             |             |              |                  |      |      |       |
| ---------- | ----------- | -------- | ------------------------------------------ | ---------- | ----------- | ----------- | ----------- | ------------ | ---------------- | ---- | ---- | ----- |
| Data       | Total Clips | TA Clips | TP Clips with different overlapping ratios |            |             |             |             |              | Duration (hours) |      |      |       |
|            |             |          | 0 %                                        | (0 ,20\] % | (20 ,40\] % | (40 ,60\] % | (60 ,80\] % | (80 ,100\] % | QQ               | SQ   | QS   | SS    |
| Training   | 20,000      | 758      | 1459                                       | 1578       | 2597        | 3886        | 4229        | 5493         | 2.06             | 4.72 | 4.68 | 11.98 |
| Validation | 5,000       | 158      | 329                                        | 412        | 634         | 1059        | 1099        | 1309         | 0.55             | 1.15 | 1.20 | 2.97  |
| Test       | 3,000       | 86       | 196                                        | 233        | 362         | 544         | 712         | 867          | 0.28             | 0.72 | 0.64 | 1.85  |

Table 1: A summation of our sparsely overlapped dataset, IEMOCAP-2Mix.

### 2.3 ActiveExtract

Detecting the speech boundary of the target speaker is a natural
approach to address the challenge of sparsely overlapped speech. In
ActiveExtract ¹¹ 1 Demo:
[https://activeextract.github.io/](https://activeextract.github.io/), we
utilize an Audio-Visual ASD module to extract frame-level speaking
activity, and the intermediate feature from ASD contains valuable
speech-lip synchronization information that can be leveraged to
disentangle the target speech.

In our implementation, we adopt TalkNet \[23\] as our ASD module.
TalkNet consists of a feature representation frontend, which includes a
Visual Encoder and an Audio Encoder, and a speaker detection backend
classifier comprising two Cross-attention networks and a Self-attention
network. The Visual Encoder captures spatial information within each
visual frame, aiming to learn the representation of lip dynamics denoted
as $`F_{v}`$. On the other hand, the Audio Encoder learns an audio
content representation denoted as $`F_{a}`$ from a vector of
Mel-frequency cepstral coefficients (MFCCs). The Cross-attention modules
in TalkNet model the interaction between audio and video features to
generate aligned audio and visual features. For instance, they produce
attention audio feature $`P_{a}`$ and attention visual feature
$`P_{v}`$. Following the Cross-attention modules, a Self-attention
module is applied to learn an audio-visual temporal speaking activity
feature denoted as $`P_{av}`$, which helps distinguish between speaking
and non-speaking frames.

$`P_{v}`$ represents the lip motion and can be utilized to disentangle
the target speech. $`P_{av}`$ is a correlation representation between
audio and visual features, which can be employed to discriminate between
speech and non-speech signals. The dimensions of $`P_{v}`$ and
$`P_{av}`$ are 128 and 256, respectively, and their lengths correspond
to the number of visual frames. We concatenate these features along the
channel dimension to obtain a new feature $`v`$, which serves as
auxiliary information to guide the target speaker extraction process.

### 2.4 Loss function

To better handle the SS scenario, we first pretrain the ActivExtract
model on highly overlapped speech, then finetune it on the sparsely
overlapped speech.

For pretraining, we adopt Signal-to-Distortion Ratio (SDR) \[24\] as the
loss function. Since there are no TA scenarios in the pretraining
dataset, the SDR loss is suitable:

```math
\mathcal{L}_{\text{SDR}}=-10\log_{10}\frac{||s||^{2}}{||\hat{s}-s||} \tag{1}
```

where $`s`$ is the ground truth and $`\hat{s}`$ is estimated speech.

For finetuning, Source-Aggregated SDR (SA-SDR) \[25\] is adopted as the
loss function. SA-SDR concatenates all output channels to compute a
global SDR, which is able to manage TA clips:

```math
\displaystyle\mathcal{L}_{\text{SA-SDR}}=-10\log_{10}\frac{\sum\limits_{k=1}^{K}||s_{k}||^{2}}{\sum\limits_{k=1}^{K}||s_{k}-\hat{s_{k}}||^{2}} \tag{2}
```

where $`K`$ denotes the number of utterances in a training batch in this
paper.

For finetuning, we also adopt Scenario-Aware Differentiated Loss (SADL)
\[11\] for comparison. SADL applies different loss functions based on
the scenario. For SS and SQ segments where the target speaker is active,
it applies $`\mathcal{L}_{\text{SDR}}`$ as the loss function. For QQ and
QS segments where the target speaker is inactive, it applies the energy
of the segments $`\mathcal{L}_{\text{E}}`$ as the loss function. Then
the total loss $`\mathcal{L}_{\text{SADL}}`$ is a weighted sum of the 4
differentiated loss values as follows:

```math
\mathcal{L}_{\text{SADL}}=\alpha\mathcal{L}_{\text{E}}^{QQ}+\beta\mathcal{L}_{\text{SDR}}^{SQ}+\gamma\mathcal{L}_{\text{SDR}}^{SS}+\delta\mathcal{L}_{\text{E}}^{QS} \tag{3}
```

where

```math
\mathcal{L}_{\text{E}}=10\log_{10}(||\hat{s}||) \tag{4}
```

and $`\alpha`$, $`\beta`$, $`\gamma`$ and $`\delta`$ are weights for the
loss. Compared to $`\mathcal{L}_{\text{SA-SDR}}`$,
$`\mathcal{L}_{\text{SADL}}`$ requires the start and end times of target
speech and interference speech, and needs to manually assign weights to
each loss.

## 3 Experimental setup

### 3.1 Dataset

1\) Highly overlapped speech dataset: VoxCeleb2-2Mix, which is used for
pretraining. VoxCeleb2 \[26\] contains 1 million synchronized videos
from over 6,112 celebrities. To construct a highly overlapped speech
mixture, we randomly select two audio utterances from different speakers
and mix them at various Signal-to-Noise Ratio (SNR) ranging from -10 dB
to 10 dB. Each utterance is trimmed to a duration of 4 seconds. Audios
are sampled at 16 kHz, and the videos are sampled at 25 FPS. We randomly
create 5,000 speech mixture clips from the VoxCeleb2 training set as our
validation set. Note that our training set is dynamically mixed during
the training process, allowing for a diverse range of mixture
configurations.

|                         |                   |                |                                   |                         |                        |            |             |             |             |              |       |
| ----------------------- | ----------------- | -------------- | --------------------------------- | ----------------------- | ---------------------- | ---------- | ----------- | ----------- | ----------- | ------------ | ----- |
| Model                   |                   | Configurations |                                   | TA Power $`\downarrow`$ | TP SI-SNR $`\uparrow`$ |            |             |             |             |              |       |
|                         |                   | Separator      | Loss                              |                         | 0 %                    | (0 ,20\] % | (20 ,40\] % | (40 ,60\] % | (60 ,80\] % | (80 ,100\] % | Avg.  |
| Mixture                 |                   | \-             | \-                                | 18.62                   | 63.57                  | 0.38       | 0.44        | -0.13       | -0.24       | -0.12        | 4.24  |
| USEV^(∗) \[11\]         |                   | DPRNN          | $`\mathcal{L}_{\text{SADL}}^{o}`$ | 18.61                   | 40.59                  | 0.37       | 0.49        | -0.16       | -0.20       | -0.13        | 2.70  |
|                         |                   |                | $`\mathcal{L}_{\text{SADL}}^{b}`$ | -2.91                   | 29.13                  | 9.44       | 6.87        | 3.44        | 2.61        | 1.56         | 5.31  |
|                         |                   |                | $`\mathcal{L}_{\text{SA-SDR}}`$   | -15.38                  | 17.37                  | 8.06       | 6.40        | 3.62        | 2.69        | 1.66         | 4.43  |
| AV-Sepformer^(∗) \[19\] |                   | AV-Sepformer   | $`\mathcal{L}_{\text{SA-SDR}}`$   | -63.22                  | 19.50                  | 5.47       | 5.07        | 3.12        | 2.28        | 1.76         | 4.03  |
|                         |                   |                | $`\mathcal{L}_{\text{SADL}}^{b}`$ | -61.89                  | 25.10                  | 7.88       | 6.88        | 4.82        | 3.92        | 3.84         | 6.17  |
| ASD+AV-Sepformer        |                   |                | $`\mathcal{L}_{\text{SDR}}`$      | -54.01                  | 16.60                  | 7.52       | 6.51        | 4.96        | 3.36        | 3.35         | 5.27  |
| ActiveExtract           | $`P_{av}\&P_{v}`$ | DPRNN          | $`\mathcal{L}_{\text{SA-SDR}}`$   | -20.04                  | 20.32                  | 9.15       | 7.73        | 5.20        | 4.00        | 3.86         | 6.15  |
|                         |                   | AV-Sepformer   | $`\mathcal{L}_{\text{SA-SDR}}`$   | -64.69                  | 35.14                  | 9.76       | 10.00       | 7.18        | 6.30        | 6.68         | 9.25  |
|                         |                   |                | $`\mathcal{L}_{\text{SADL}}^{b}`$ | -49.41                  | 43.14                  | 11.18      | 10.25       | 8.32        | 7.33        | 7.58         | 10.67 |
|                         | $`P_{v}`$         | AV-Sepformer   | $`\mathcal{L}_{\text{SADL}}^{b}`$ | -57.57                  | 34.47                  | 11.89      | 10.39       | 8.47        | 7.41        | 7.34         | 10.13 |
|                         | $`P_{av}`$        |                |                                   | -47.05                  | 39.07                  | 11.85      | 10.42       | 8.16        | 7.16        | 6.91         | 10.20 |

Table 2: Performance on the test set of IEMOCAP-2Mix with different
overlapping ratios. $`\downarrow`$ denotes that a lower value indicates
better performance. $`\uparrow`$ denotes that a higher value indicates
better performance. $`\mathcal{L}_{\text{SADL}}^{o}`$ and
$`\mathcal{L}_{\text{SADL}}^{b}`$ adopt different weight settings of
each scenario loss. ‘\*’ denotes we replicate the model and retrain it
on our dataset. We have also chosen different model structures as
separator for comparison.

2\) Sparsely overlapped speech dataset: IEMOCAP-2Mix is used to finetune
and test our proposed model. We create sparsely overlapped mixtures by
selecting 2 utterances from the Interactive Emotional Dyadic Motion
Capture (IEMOCAP) dataset \[27\]. IEMOCAP consists of 12 hours of 150
dyadic multi-modal conversations, each containing 2 speakers, with a
total of 10 speakers in the dataset. It covers speaking and quiet
scenarios in conversations. We follow the setting ²² 2
[https://github.com/zexupan/USEV](https://github.com/zexupan/USEV) in
previous work \[11\] to create the IEMOCAP-2Mix dataset. Audios are
sampled at 16 kHz and videos are sampled at 25 FPS. And there are
20,000, 5,000 and 3,000 utterances in training, validation and test set,
respectively³³ 3 The amount of training set used in \[11\] is 20 times
larger than ours.. The duration of the utterances in our dataset ranges
from 3 to 6 seconds. The mixing SNR is set between -10 dB to 10 dB. Due
to the limited number of speakers in IEMOCAP, speakers in the above
three sets are overlapped but utterances are not. IEMOCAP-2Mix
encompasses speech under various scenarios, resulting in different
overlapping ratios, as reported in Table 1. It contains TA clips and TP
clips, and the overlapping ratio is calculated by dividing the duration
of the overlapped segment by the total duration of no-silence speech,
i.e., SS/(SQ+QS+SS).

### 3.2 Implementation details

#### 3.2.1 Training procedure

The overall training of ActiveExtract consists of three stages⁴⁴ 4 Code:
[https://github.com/mrjunjieli/ActiveExtract](https://github.com/mrjunjieli/ActiveExtract).

1\) ASD module is first pretrained using TalkSet \[23\], which is
selected from LRS3 \[28\] and VoxCeleb2 \[26\].

2\) To better handle overlapped speech scenarios, the entire
ActiveExtract is first pretrained on highly overlapped speech dataset,
VoxCeleb2-2Mix, using $`\mathcal{L}_{\text{SDR}}`$.

3\) To adapt to sparsely overlapped speech scenarios, the entire
ActiveExtract is finetuned on sparsely overlapped speech dataset,
IEMOCAP-2Mix, using $`\mathcal{L}_{\text{SA-SDR}}`$ or
$`\mathcal{L}_{\text{SADL}}`$.

#### 3.2.2 Training setup

For the pretraining and finetuning stage, we set the initial learning
rate as 10e-4 with Adam optimizer. If the validation loss has not been
decreased for 3 epochs, we halve the learning rate. If the best
validation loss has not been improved for 10 consecutive epochs, we stop
the training procedure. We set the maximum number of training epochs to
100 and 30 for the pretraining stage and finetuning stage, respectively.

#### 3.2.3 Baselines

USEV \[11\] consists of a lipreading pretrained visual frontend and a
DPRNN \[22\] separator. The L, B, N, R and K in USEV are set to 40, 64,
256, 6 and 100 according to \[11\].

AV-Sepformer \[19\] also has a lipreading pretrained visual frontend.
Its separator consists of IntraTransformer, CrossModalTransformer and
InterTransformer. Different from \[19\], we set L, C,
$`\text{N}_{\text{intra}}`$, $`\text{N}_{\text{inter}}`$, N and
$`\text{N}_{\text{head}}`$ to 16, 160, 4, 4, 256 and 8.

ASD+AV-Sepformer refers to a sequential combination of ASD and
AV-Sepformer. In this case, the AV-Sepformer is finetuned on TP clips
from IEMOCAP-2Mix using $`\mathcal{L}_{\text{SDR}}`$. If ASD predicts
the target speaker as active, then this system outputs speech estimated
from AV-Sepformer. Otherwise, the system outputs zero.

### 3.3 Evaluation metrics

To evaluate the performance of recovering target signal and suppressing
interference speech, we utilize two metrics: SI-SNR (dB) \[24, 29\] and
Power (dB/s) \[11\]. These metrics are shown as follows:

```math
\text{SI-SNR}=10\log_{10}\frac{||\frac{<\hat{s},s>s}{||s||^{2}}||^{2}}{||\hat{s}-\frac{<\hat{s},s>}{||s||^{2}}||} \tag{5}
```

```math
\text{Power}=10\log_{10}\frac{||\hat{s}||^{2}}{T_{s}} \tag{6}
```

where $`T_{s}`$ denotes duration of $`\hat{s}`$ in seconds. The SI-SNR
metric is used to evaluate the performance when the target signal is
present, while the Power metric assesses the performance when the target
signal is absent.

## 4 Results

### 4.1 Comparative studies

Table 2 presents a comparison of model performance using different
separators and loss functions across various overlapping ratios. The
weights $`\{\alpha,\beta,\gamma,\delta\}`$ used in
$`\mathcal{L}_{\text{SADL}}^{o}`$ and $`\mathcal{L}_{\text{SADL}}^{b}`$
are set to $`\{0.005,1,1,0.005\}`$ and $`\{0.0005,0.1,1,0.005\}`$,
respectively. $`\mathcal{L}_{\text{SADL}}^{o}`$ represents the original
weight settings from USEV \[11\], while
$`\mathcal{L}_{\text{SADL}}^{b}`$ represents the best weight settings
discovered in our experiments.

1\) Loss function: Irrespective of the model used,
$`\mathcal{L}_{\text{SADL}}`$ consistently outperforms
$`\mathcal{L}_{\text{SA-SDR}}`$ on TP clips, whereas
$`\mathcal{L}_{\text{SA-SDR}}`$ exhibits superior performance on TA
clips. This difference in performance could be attributed to the weights
assigned to the SQ and SS scenarios in $`\mathcal{L}_{\text{SADL}}`$. It
is worth noting that the performance of $`\mathcal{L}_{\text{SADL}}`$ is
highly dependent on the weights assigned to each scenario, resulting in
a substantial performance gap between $`\mathcal{L}_{\text{SADL}}^{o}`$
and $`\mathcal{L}_{\text{SADL}}^{b}`$. However, regardless of the loss
function used, ActiveExtract demonstrates improved performance compared
to the baselines by incorporating speaking activity information through
the ASD module.

2\) Separator: Then we compare the performance of ActiveExtract using
different separator backbones, such as AV-Sepformer separator and DPRNN
separator. For both separator backbones, ActiveExtract demonstrates
significant improvements over their respective baselines. Particularly,
when AV-Sepformer was employed as the separator, ActiveExtract
demonstrated an average improvement of more than 4 dB compared to
AV-Sepformer baseline on TP clips. This finding indicates that our ASD
pretrained visual frontend is more suitable than a lipreading pretrained
visual frontend for real-world conversations. However, the performance
of ASD+AV-Sepformer is relatively poor, as it heavily relies on the
accuracy of the binary output from ASD. Any incorrect predictions by ASD
significantly impact the system’s performance. That is why we utilize
intermediate features of ASD rather than its binary output to design our
model ActiveExtract.

### 4.2 Ablation studies

When considering both $`P_{v}`$ and $`P_{av}`$, the model achieves a
significant improvement than previous methods. When considering
$`P_{av}`$ or $`P_{v}`$ only, the model still achieves competitive
performance, although slightly worse than considering both. This
suggests that both $`P_{v}`$ and $`P_{av}`$ features contribute to the
overall performance and complement each other. Moreover, when
considering $`P_{av}`$ only, system can perform slightly better than
using $`P_{v}`$ only across different overlapping ratios, except 0%
overlapping ratio scenario. This finding suggests that $`P_{av}`$
contains more valuable speaking activity information and proves to be
more effective in the task of target speaker extraction. On the other
hand, $`P_{v}`$ plays a crucial role to avoid speech distortion.

## 5 Conclusions

In this paper, we propose ActiveExtract, an innovative audio-visual
model specifically designed to tackle the challenge of sparsely
overlapped speech. By leveraging speaking activity information,
ActiveExtract effectively distinguishes between speech and non-speech
signals, enabling accurate extraction of the target speaker. Our
experimental results demonstrate the remarkable performance of
ActiveExtract in extracting the target speech while suppressing
interference from other speakers, which effectively addresses the
problem of target speaker extraction on real-world conversations.

## References

- \[1\] A. W. Bronkhorst, “The cocktail-party problem revisited: early
  processing and selection of multi-talker speech,” Attention,
  Perception, & Psychophysics, vol. 77, no. 5, pp. 1465–1487, 2015.
- \[2\] E. C. Cherry, “Some experiments on the recognition of speech,
  with one and with two ears,” The Journal of the acoustical society of
  America, vol. 25, no. 5, pp. 975–979, 1953.
- \[3\] K. Zmolikova, M. Delcroix, T. Ochiai, K. Kinoshita, J. Černockỳ,
  and D. Yu, “Neural target speech extraction: An overview,” IEEE Signal
  Processing Magazine, vol. 40, no. 3, pp. 8–29, 2023.
- \[4\] K. Žmolíková, M. Delcroix, K. Kinoshita, T. Ochiai, T. Nakatani,
  L. Burget, and J. Černockỳ, “Speakerbeam: Speaker aware neural network
  for target speaker extraction in speech mixtures,” IEEE Journal of
  Selected Topics in Signal Processing, vol. 13, no. 4, pp.
  800–814, 2019.
- \[5\] C. Xu, W. Rao, E. S. Chng, and H. Li, “SpEx: Multi-scale time
  domain speaker extraction network,” IEEE/ACM Trans. Audio, Speech,
  Lang. Process., vol. 28, pp. 1370–1384, 2020.
- \[6\] M. Ge, C. Xu, L. Wang, E. S. Chng, J. Dang, and H. Li, “SpEx+: A
  Complete Time Domain Speaker Extraction Network,” in Proc.
  Interspeech, 2020.
- \[7\] Ö. Çetin and E. Shriberg, “Analysis of overlaps in meetings by
  dialog factors, hot spots, speakers, and collection site: Insights for
  automatic speech recognition,” in Ninth international conference on
  spoken language processing, 2006.
- \[8\] M. Delcroix, K. Zmolikova, T. Ochiai, K. Kinoshita, and
  T. Nakatani, “Speaker activity driven neural speech extraction,” in
  Proc. ICASSP. IEEE, 2021.
- \[9\] Y. Hao, J. Xu, P. Zhang, and B. Xu, “Wase: Learning when to
  attend for speaker extraction in cocktail party environments,” in
  Proc. ICASSP. IEEE, 2021.
- \[10\] Q. Lin, L. Yang, X. Wang, L. Xie, C. Jia, and J. Wang,
  “Sparsely overlapped speech training in the time domain: Joint
  learning of target speech separation and personal vad benefits,” in
  2021 Asia-Pacific Signal and Information Processing Association Annual
  Summit and Conference (APSIPA ASC). IEEE, 2021.
- \[11\] Z. Pan, M. Ge, and H. Li, “USEV: Universal speaker extraction
  with visual cue,” IEEE/ACM Trans. Audio, Speech, Lang. Process., vol.
  30, pp. 3032–3045, 2022.
- \[12\] D. Michelsanti, Z.-H. Tan, S.-X. Zhang, Y. Xu, M. Yu, D. Yu,
  and J. Jensen, “An overview of deep-learning-based audio-visual speech
  enhancement and separation,” IEEE/ACM Trans. Audio, Speech, Lang.
  Process., vol. 29, pp. 1368–1396, 2021.
- \[13\] J. Li, M. Ge, Z. Pan, R. Cao, L. Wang, J. Dang, and S. Zhang,
  “Rethinking the visual cues in audio-visual speaker extraction,” in
  Proc. Interspeech, 2023.
- \[14\] Z. Pan, R. Tao, C. Xu, and H. Li, “Selective listening by
  synchronizing speech with lips,” IEEE/ACM Trans. Audio, Speech, Lang.
  Process., vol. 30, pp. 1650–1664, 2022.
- \[15\] J. Xiong, Y. Zhou, P. Zhang, L. Xie, W. Huang, and Y. Zha,
  “Look&listen: Multi-modal correlation learning for active speaker
  detection and speech enhancement,” IEEE Trans. Multimedia, 2022.
- \[16\] J. Wu, Y. Xu, S.-X. Zhang, L.-W. Chen, M. Yu, L. Xie, and
  D. Yu, “Time domain audio visual speech separation,” in Proc. ASRU.
  IEEE, 2019.
- \[17\] T. Afouras, J. S. Chung, A. Senior, O. Vinyals, and
  A. Zisserman, “Deep audio-visual speech recognition,” IEEE
  transactions on pattern analysis and machine intelligence, vol. 44,
  no. 12, pp. 8717–8727, 2018.
- \[18\] T. Afouras, J. S. Chung, and A. Zisserman, “The conversation:
  Deep audio-visual speech enhancement,” in INTERSPEECH, 2018.
- \[19\] J. Lin, X. Cai, H. Dinkel, J. Chen, Z. Yan, Y. Wang, J. Zhang,
  Z. Wu, Y. Wang, and H. Meng, “AV-Sepformer: Cross-Attention Sepformer
  for Audio-Visual Target Speaker Extraction,” in Proc. ICASSP.
  IEEE, 2023.
- \[20\] M. Borsdorf, C. Xu, H. Li, and T. Schultz, “Universal speaker
  extraction in the presence and absence of target speakers for speech
  of one and two talkers.,” in Interspeech, 2021.
- \[21\] C. Subakan, M. Ravanelli, S. Cornell, M. Bronzi, and J. Zhong,
  “Attention is all you need in speech separation,” in Proc. ICASSP.
  IEEE, 2021.
- \[22\] Y. Luo, Z. Chen, and T. Yoshioka, “Dual-path rnn: efficient
  long sequence modeling for time-domain single-channel speech
  separation,” in Proc. ICASSP. IEEE, 2020.
- \[23\] R. Tao, Z. Pan, R. K. Das, X. Qian, M. Z. Shou, and H. Li, “Is
  Someone Speaking? Exploring Long-term Temporal Features for
  Audio-visual Active Speaker Detection,” in Proc. ACM Multimedia, 2021.
- \[24\] J. Le Roux, S. Wisdom, H. Erdogan, and J. R. Hershey,
  “SDR–half-baked or well done?,” in Proc. ICASSP. IEEE, 2019.
- \[25\] T. von Neumann, K. Kinoshita, C. Boeddeker, M. Delcroix, and
  R. Haeb-Umbach, “SA-SDR: A novel loss function for separation of
  meeting style data,” in Proc. ICASSP. IEEE, 2022.
- \[26\] J. S. Chung, A. Nagrani, and A. Zisserman, “VoxCeleb2: Deep
  Speaker Recognition,” arXiv preprint arXiv:1806.05622, 2018.
- \[27\] C. Busso, M. Bulut, C.-C. Lee, A. Kazemzadeh, E. Mower, S. Kim,
  J. N. Chang, S. Lee, and S. S. Narayanan, “IEMOCAP: Interactive
  emotional dyadic motion capture database,” Language resources and
  evaluation, vol. 42, pp. 335–359, 2008.
- \[28\] T. Afouras, J. S. Chung, and A. Zisserman, “LRS3-TED: a
  large-scale dataset for visual speech recognition,” arXiv preprint
  arXiv:1809.00496, 2018.
- \[29\] Y. Luo and N. Mesgarani, “Conv-TasNet: Surpassing Ideal
  Time–Frequency Magnitude Masking for Speech Separation,” IEEE/ACM
  transactions on audio, speech, and language processing, vol. 27, no.
  8, pp. 1256–1266, 2019.
