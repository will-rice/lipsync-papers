---
identifier: arxiv:2511.22488
title: AI killed the video star. Audio-driven diffusion model for expressive talking head generation
authors:
  - Baptiste Chopin
  - Tashvik Dhamija
  - Pranav Balaji
  - Yaohui Wang
  - Antitza Dantcheva
published: "2025-11-27T00:00:00+00:00"
url: https://arxiv.org/abs/2511.22488
source: arxiv
doi: null
arxiv_id: "2511.22488"
categories:
  - cs.CV
---

# AI killed the video star. Audio-driven diffusion model for expressive talking head generation

Baptiste Chopin Email: <baptiste.chopin@inria.fr> Affiliation: Centre
INRIA d’Université Côte d’Azur, France    Tashvik Dhamija
Email: <tashvik.dhamija@inria.fr> Affiliation: Centre INRIA d’Université
Côte d’Azur, France    Pranav Balaji Email: <pranav.balaji@inria.fr>
Affiliation: Centre INRIA d’Université Côte d’Azur, France    Yaohui
Wang Email: <wangyaohui@pjlab.org.cn> Affiliation: Shanghai Artificial
Intelligence Laboratory, China    Antitza Dantcheva
Email: <antitza.dantcheva@inria.fr> Affiliation: Centre INRIA
d’Université Côte d’Azur, France

###### Abstract

We propose Dimitra++, a novel framework for audio-driven talking head
generation, streamlined to learn lip motion, facial expression, as well
as head pose motion. Specifically, we propose a conditional Motion
Diffusion Transformer (cMDT) to model facial motion sequences, employing
a 3D representation. The cMDT is conditioned on two inputs: a reference
facial image, which determines appearance, as well as an audio sequence,
which drives the motion. Quantitative and qualitative experiments, as
well as a user study on two widely employed datasets, i.e., VoxCeleb2
and CelebV-HQ, suggest that Dimitra++ is able to outperform existing
approaches in generating realistic talking heads imparting lip motion,
facial expression, and head pose. Code and qualitative results are
provided on our project page:
[https://tashvikdhamija.github.io/dimitra/](https://tashvikdhamija.github.io/dimitra/).

###### keywords

Talking Head Generation, Diffusion Model, Video Generation

## 1 Introduction

Talking head generation aims at animating face images, placing emphasis
on generation of realistic appearance and motion. The tremendous
advancement of generative models has significantly improved video
generation, enabling applications in digital humans, Augmented reality
(AR), Virtual Reality (VR), and filmmaking.

While video-driven talking head generation has become highly
realistic Siarohin et al. (2019); Wang et al. (2022); Zhao and Zhang
(2022); Siarohin et al. (2021), animation driven by audio-speech allows
for additional applications such as video games and chatbots.
Audio-driven talking head generation models Hong et al. (2022); Guo
et al. (2021); Prajwal et al. (2020) entail the animation of a face
image by synchronizing audio-speech to lip motion. Hence, related
work Prajwal et al. (2020); Guan et al. (2023) predominantly focuses on
generating lip motion. However, it is only when head pose and facial
expressions are animated that talking heads appear realistic, as such
facial behavior is crucial in human communication. Motivated by this,
recent methods Ma et al. (2023); Ye et al. (2024) attempt to incorporate
such facial behavior. Related methods have primarily utilized additional
existing video sequences, in order to condition the generation of facial
expression. W.r.t. head pose, associated movement has been mainly
directly transferred from real video sequences to generated videos,
which leads to mismatched head pose and audio-speech.

Deviating from the above, in this work, we introduce Dimitra++, a novel
framework for audio-driven talking head generation, streamlined to
animate a face image locally and globally based on audio. Specifically,
we place emphasis on generating natural and diverse face motion and
appearance by learning intrinsically behavior of talking faces that
includes motion of lip, head pose, as well as facial expressions -
directly from an audio input. Towards this, we propose a conditional
Motion Diffusion Transformer (cMDT), which accepts a reference facial
image, as well as an audio sequence as inputs. In particular, the latter
utilizes an intermediate 3D mesh representation that facilitates
generation of facial motion, namely 3D Morphable Model (3DMM) Deng
et al. (2019). This is beneficial in reducing the number of parameters
of Dimitra++ and improving head motion in the 3D space. In addition,
3DMMs allow for flexibility w.r.t. image resolution, as we are able to
simply alter the final video renderer. Finally, 3DMM enables a
conversion to other 3D mesh formats, _e.g.,_ such employed for virtual
avatars.

Our main contributions include the following.

- •
  We introduce a novel audio-driven talking head generation model,
  referred to as Dimitra++, which generates motion pertained to lips,
  expressions, as well as head pose in a reference facial image based on
  a single audio sequence. Deviating from previous methods, we locally
  animate the mouth, as well as globally the entire face by generating
  facial expressions and head pose - without additional inputs. Such
  facial behavior is merely extracted and learned from audio sequences.
- •
  We conduct large-scale experiments to quantitatively and qualitatively
  demonstrate that the videos generated by Dimitra++ are realistic,
  imparting expressive and natural motion in contrast to
  state-of-the-art (SotA).
- •
  We provide clear and detailed training and testing protocols for
  VoxCeleb2 and CelebV-HQ in the context of audio-driven talking head
  generation. This is instrumental in future research, in order to
  conduct a fair comparison with SotA. We also analyze commonly used
  metrics for talking head generation and conclude that those are not
  adequate in evaluating the quality of generated video quality.

## 2 Related Work

Talking head generation can be categorized into (i) video- and (ii)
audio-driven based on driving modalities. We proceed to elaborate on
both.

(i) Video-driven methods generally utilize a driving video, in order to
animate an input face image. Such methods effectively swap identities,
retaining motion from a driving video and reenacting a target face
image. While such methods often used GAN inversion Oorloff and Yacoob
(2023); Bounareli et al. (2023) or motion flow Tao et al. (2023), SotA
approaches focused on manipulating directly the latent space Ni et al.
(2023); Pang et al. (2023); Wang et al. (2022). While video-driven
methods achieved impressive results, we note that this is due to strong
conditioning, viz. the output is controlled by a video that contains all
information pertaining to expression, head pose and lip motion. While
this is beneficial w.r.t. realistic motion, it is also limiting, as it
withdraws the ability to control e.g., specific parts of the output or
to include randomness in the generation process. In contrast,
conditioning a talking head on audio data entails such options, which
constitutes the setting of interest in this work.

(ii) Audio-driven methods can be person specific Ji et al. (2021); Fried
et al. (2019), where videos are generated of persons who are present in
the training set, clearly limiting the generation setting. Related to
our work, person agnostic methods are able to animate unknown identities
in RGB Zhou et al. (2021); Wang et al. (2023), neural radiance fields
Guo et al. (2021), facial landmarks in a 3D space Gururani et al.
(2023); Suzhen et al. (2021), as well as mesh representations Ma et al.
(2023); Zhang et al. (2023); Zhang et al. (2021); Thies et al. (2020)
employing numerous architectures such as long short-term memory (LSTM)
frameworks Zhou et al. (2020), convolutional neural networks (CNNs)
Prajwal et al. (2020) or, diffusion models Yu et al. (2023). More
recently, some approaches have attempted to leverage diffusion models
pretrained for image generation, in order to increase the quality of
generated talking head videos Wei et al. (2024); Zhiyuan et al. (2024).
It is worth noting that there exist methods that animate 3D meshes
Thambiraja et al. (2023); Ye et al. (2025); Nocentini et al. (2024) or
that use NeRF Ye et al. (2023a); Ye et al. (2023b), deviating from our
work, as our framework Dimitra++ provides an RGB video as output.
Originally, methods focused on generating merely lip motion, rendering
generated videos rather unrealistic Prajwal et al. (2020). More
recently, research has focused on generating motion pertaining to the
entire face, including facial expression and head pose, however
harnessing such directly as strong conditions from real video sequences,
which are required as additional inputs Ma et al. (2023); Ma et al.
(2023). We note that such methods provide good results, in case that
expression and head pose sequences are manually selected. In these
methods audio has been encoded in various manners. Models for talking
head generation frequently have adopted pretrained audio encoder
Thambiraja et al. (2023) or have trained their own encoder based on
acoustic features extracted from audio Gururani et al. (2023) _e.g.,_
Mel Frequency Cepstrum Coefficients (MFCC) or Wav2Vec features Baevski
et al. (2020). Other works attempted to rather extract phonemes from
audio Ma et al. (2023). We note that phonemes constitute the smallest
discrete speech units and contain essential information for word
articulation. Phoneme based methods are more resilient to noise than
audio feature based methods. However, phonemes are language-specific,
hindering a multi-language setting, do not encode any information about
the intensity of the audio (_e.g.,_ screaming versus whispering) and
associated pacing information is sub-optimal.

Diffusion Models Sohl-Dickstein et al. (2015); Ho et al. (2020) have
shown remarkable results in several tasks including image generation Ho
et al. (2020); Zhou et al. (2023); Yu and Chien (2025), molecule
generation Hoogeboom et al. (2022), as well as video generation Harvey
et al. (2022); Wu et al. (2023); Zhang et al. (2025); Lin et al. (2025).
Related to our setting, diffusion models have been proposed towards
generation of face images Huang et al. (2023); Kim et al. (2023); Song
et al. (2025), as well as of talking heads Stypułkowski et al. (2024);
Du et al. (2023). However, existing methods have not generated head pose
or facial expression, while being dataset specific. We here propose a
diffusion model, designed to generate a video of talking heads, endowed
with local lip motion and facial expression, as well as global head
pose, animating facial images of identities beyond the training set
based on an audio-input.

![](arxiv-2511-22488--1eb6ab8bacda.figures/figure-1.webp)

Figure 1: Dimitra++ pipeline. Dimitra++ comprises three main parts, a
Motion Modeling Module, a Conditional Motion Diffusion Transformer
(cMDT) and a Video Renderer. In the training stage, 3D meshes (3DMM) are
extracted from a video by the Motion Modeling Model. They are used by
the cMDT jointly with features extracted from an audio sequence, to
noise then denoise the 3DMM sequence. In the inference stage, using an
audio sequence and an identity 3DMM as condition, cMDT aims at
generating a 3DMM sequence from Gaussian noise. Finally, the Video
Renderer transforms the 3DMM sequence into an RGB video.

## 3 Method

In this work, our goal is to generate RGB videos, where a reference
facial image has been animated based on a provided audio-speech input.
Towards this, we introduce Dimitra++, composed of three parts (see
Fig. 1), namely a Motion Modeling Module, a Conditional Motion Diffusion
Transformer (cMDT) and a Video Renderer. The Motion Modeling Module
extracts motion features from the RGB image using 3D mesh. Then the cMDT
extracts relevant features from audio that jointly, with the 3D mesh,
are targeted to generate a 3D mesh sequence of facial motion. Finally,
the Video Renderer converts the meshes into the RGB space, in order to
create an RGB video. We proceed to elaborate below.

### 3.1 Motion Modeling Module

While we seek to generate RGB videos, recent work Zhang et al. (2023)
has showcased that generating mesh representations allows for increased
control of generated motion in the 3D space that contributes to
realistic generation results, while highly limiting parameters in the
network. Motivated by this, we here adopt a facial mesh representation,
namely the 3DMM representation proposed by Deng _et al._ Deng et al.
(2019). Firstly, we encode the RGB data into 3D meshes by adopting an
encoder Deng et al. (2019) endowed with 257 parameters, representing a
mesh. We select this encoder for its resilience _w.r.t._ resolution,
effectiveness and ability to be easily converted into other formats. The
parameters encode texture, identity, luminosity, and importantly 64
parameters, encoding facial landmarks and 6 parameters representing
global head pose (rotation and translation). In the following, we only
refer to these 64+6 parameters as facial features. We note that out of
the 64 facial parameters, 13 encode the mouth region. Formally, from a
video, we obtain a 3DMM sequence $`x^{1:N}={x^{1},...,x^{N}}`$ with
$`x^{i}\in\mathbb{R}^{d}`$ denoting a single 3DMM frame containing $`d`$
motion parameters and $`N`$ frames in the sequence. We note that other
3D face representation approaches such as Li et al. (2017) can be used
in the motion modeling module. More recent 3D face representation might
improve expressivity of the generated 3D face, however requires an
adequate video renderer to obtain RGB videos, which is challenging.

### 3.2 Conditional Motion Diffusion Transformer (cMDT)

We formulate talking head generation as a reverse diffusion process and
propose a Conditional Motion Diffusion Transformer (cMDT) to learn this
process. The cMDT takes an audio sequence and the 3DMM representation of
a face (Sec. 3.1) towards generating a 3DMM sequence of facial motion.
The cMDT can be divided into Audio Feature Extractor, Motion Transformer
and Video Renderer, three parts.

#### 3.2.1 Diffusion background

Denoising diffusion probabilistic models (DDPMs) Sohl-Dickstein et al.
(2015) are powerful generative models, that have achieved remarkable
results in image synthesis Saharia et al. (2022), video synthesis Singer
et al. (2023) and 3D motion generation Tevet et al. (2023). DDPMs entail
two processes, namely forward diffusion, as well as reverse diffusion.
During the forward diffusion process, Gaussian noise is gradually added
to the data up to the point, the data becomes Gaussian noise. On the
other hand, during the reverse process, a neural model learns to
gradually denoise the data.

The forward process is a Markov chain that gradually adds noise
according to a variance schedule $`\beta_{t}`$ on a real sample from the
real data distribution $`x_{0}{\sim}q(x)`$. The goal is to obtain
$`q(x_{1:T}|x_{0})`$ with $`x_{1}`$ to $`x_{T}`$ the latent data

```math
\displaystyle q(x_{1:T}|x_{0}):=\prod_{t=1}^{T}q(x_{t}|x_{t-1}), \tag{1}
```

```math
\displaystyle q(x_{t}|x_{t-1}):=\mathcal{N}\left(x_{t};\sqrt{1-\beta_{t}}x_{t-1},\beta_{t}\mathbf{I}\right).
```

The reverse diffusion process is also a Markov chain, however here it is
used to remove the noise. Formally, the reverse process
$`p_{\theta}(x_{0:T})`$ removes noise from $`x_{T}`$, recursively prior
to obtaining the real data $`x_{0}`$. An arbitrary condition $`c`$ can
also be utilized during the reverse process. With
$`p(x_{T})=\mathcal{N}(x_{T};\mathbf{0},\mathbf{I})`$

```math
\displaystyle p(x_{0:T}):=p(x_{T})\prod_{t=1}^{T}p_{\theta}(x_{t-1}|x_{t}), \tag{2}
```

```math
\displaystyle p_{\theta}(x_{t-1}|x_{t}):=\mathcal{N}(x_{t-1};\mu_{\theta}(x_{t},t,c),\Sigma_{\theta}(x_{t},t,c)).
```

Here, the goal is to estimate $`\mu_{\theta}(x_{t},t,c)`$ and
$`\Sigma_{\theta}(x_{t},t,c)`$. Ho _et al._ Ho et al. (2020) found that
$`\Sigma_{\theta}(x_{t},t,c){=}\sigma_{t}^{2}\mathbf{I}`$ can be
utilized and set $`\sigma_{t}`$ as a constant. Further, the authors
observed that $`\mu_{\theta}(x_{t},t,c)`$ can be replaced with

```math
\mu_{\theta}(x_{t},t,c)=\frac{1}{\sqrt{\alpha_{t}}}\left(x_{t}-\frac{1-\alpha_{t}}{\sqrt{1-\overline{\alpha_{t}}}}\epsilon_{\theta}(x_{t},t,c)\right). \tag{3}
```

Then, we only need to estimate $`\epsilon_{\theta}(x_{t},t,c)`$ to
denoise the latent data, as we can easily find $`x_{t-1}`$ with

```math
x_{t-1}=\frac{1}{\sqrt{\alpha_{t}}}\left(x_{t}-\frac{1-\alpha_{t}}{\sqrt{1-\overline{\alpha_{t}}}}\epsilon_{\theta}(x_{t},t,c)\right)+\sigma_{t}\gamma, \tag{4}
```

with $`\gamma{\sim}\mathcal{N}(\mathbf{0},\mathbf{I})`$. In this work,
we have
$`\sigma_{t}{=}\operatorname{log}\left(\beta_{t}\dfrac{1-\alpha_{t-1}}{1-\alpha_{t}}\right)`$,
following Ho _et al._ Ho et al. (2020). However, unlike them, we do not
optimize $`\epsilon_{\theta}(x_{t},t,c)`$ directly, instead following
Ramesh _et al._ Ramesh et al. (2022) by employing the following loss to
minimize the distance between the output of a multi-condition
Transformer network $`\hat{x}^{1:N}_{0}=f(x_{t},t,c)`$, as defined in
the next subsection and the real data $`x_{0}`$

```math
\displaystyle L_{diff}:= \displaystyle E_{t\in[1,T],x_{0}\sim q(x_{0})}[\|x_{0}-\hat{x}^{1:N}_{0}\|^{2}]. \tag{5}
```

#### 3.2.2 Audio Feature Extractor

Towards employing audio sequences as condition, we extract relevant
features from raw audio. This is the role of the audio feature
extractor. Dimitra++ uses audio features extracted with WavLM Chen
et al. (2022), which provide better representation than other deep
features such as Wav2VecBaevski et al. (2020) and lead to increased
performance. Additionally, compared to methods based on text and
phonemes, it reduces the need for preprocessing of the audio sequence
and allows generalization to unseen languages by removing the text and
phoneme inputs. Formally we obtain $`a^{1:N}={a^{1},...,a^{N}}`$ a WavLM
feature sequence with $`a_{i}\in\mathbb{N}`$ being the features in one
frame.

#### 3.2.3 Motion Transformer

We propose a Transformer that accepts as input a WavLM feature sequence
$`a^{1:N}`$ and the first frame of the 3DMM sequence $`x^{1}_{0}`$ to
condition the network on the first pose of the sequence to ensure that
the generated 3DMM sequence starts from the original position. We
formulate the facial motion generation as a reverse diffusion problem,
where we sample a random noise $`x^{1:N}_{T}`$ towards obtaining a real
3DMM, representing the facial motion corresponding to the inputs. We
propose in this context a Transformer architecture to learn the
denoising process. In this architecture, $`a^{1:N}`$ is encoded using
simple trainable Transformer encoder and $`x^{1}_{0}`$ is encoded using
a simple MLP encoder. $`x^{1:N}_{t}`$ firstly passes through an
embedding layer, followed by a positional encoding layer that encodes
the temporal information from each frame in the sequence. Then we add
the encoding of $`a^{1:N}`$ to $`x^{1:N}_{t}`$, in order to obtain
$`h^{1:N}_{t}`$. Next, we perform self attention followed a cross
attention operations with the encoding of $`x^{1}_{0}`$. The output of
the cross attention layer is concatenated with the output of the self
attention. Next, the dimension of the concatenated latent encoding is
reduced and it goes through several feedforward layers. Finally, after 8
such Transformer layers, the data trans-passes through a final linear
layer. The output of this linear layer has the goal to optimize the
losses. The architecture is illustrated in Figure 2. Towards reducing
complexity, all attention layers employ efficient attention Shen et al.
(2021).

![](arxiv-2511-22488--1eb6ab8bacda.figures/figure-2.svg)

Figure 2: Conditional Motion Diffusion Transformer (cMDT). cMDT takes an
audio sequence and a 3DMM frame as condition using two different
encoders, i.e., ID Encoder and Audio Encoder. A transformer diffusion
decoder is applied to denoise a sequence of noises to facial motions
based on input conditions.

#### 3.2.4 Learning

In our experiments, we obtain improved results, in case that we train
separate models for lip motion, facial expression and head pose. This is
partly due to the unbalanced number of parameters between each component
(13 for lips, 51 for face, 6 for head pose), as well as the scale
difference between each component, (i.e., lip-area encompasses small
amplitude and high frequency, whereas head motion entails high amplitude
and low frequency. Because these scale differences involve both, spatial
(amplitude) and temporal (frequency) aspects, it is challenging to solve
them simply by normalizing the data or weighting separate losses. In our
ablation study 4.6, we show results of experiments performed on a
unified model for lips, face and head pose with separate losses and
weight for each. The results show a significant performance decrease,
indicating the necessity of 3 separate models. Furthermore, using three
separate models allows for more flexibility in the training scheme,
_i.e., training on different datasets for lips and head pose, in order
to obtain best quality for both types of motion._ Consequently, we train
three separate models with same network architecture and same losses
except for the head pose model. In these, for
$`x^{i}\in\mathbb{R}^{d}`$, $`d=13`$, $`d=51`$ and $`d=6`$ for the lip
model, facial expression model and head pose model respectively. We only
utilize the weighted diffusion loss $`L_{G}=\lambda\times L_{diff}`$ as
training loss for the lips and expression models. Head pose, however is
very sensitive to the previous pose in the sequence, and discontinuities
in the generation are more noticeable, in particular when generating
recursively, in order to obtain long sequences. To limit these
discontinuities, in addition to giving the first pose as input, we add a
first pose diffusion loss that corresponds to diffusion only on the
first frame $`x^{1}_{t}`$. Consequently, the loss for the head pose
model is $`L_{G}=\lambda\times L_{diff}+L_{first}`$. $`\lambda=6`$ in
our implementation.

### 3.3 Video Renderer

To transfer the generated 3DMM data to video space, we utilize a
pretrained image renderer, proposed by Ren et al. Ren et al. (2021) that
is able to generate videos with $`256\times 256`$ resolution from a 3DMM
input. We retrained the network on the CelebV-HQ dataset, for the
purpose of generating videos in resolutions up to $`512\times 512`$. The
above constitutes an image based method and thus we render each frame
independently. This means that smoothness in the generated videos stems
from CMDT rather than from the video renderer. Nevertheless, we note
that 3DMM data is not limited to this resolution, and a different
renderer would allow for higher resolutions. Furthermore, 3DMM is
transferable to other 3D mesh formats, enabling versatility in
applications. Towards removing artifacts and allowing a seamless
upscaling, we append RestoreFormer++ Wang et al. (2023) to the
framework.

## 4 Experiments

### 4.1 Implementation

As discussed in Section 3.2.4, we train three networks separately, for
lips, face and head pose, respectively. We train each network for
$`200`$ epochs on one Nvidia RTX 6000 GPU using pytorch. Training takes
approximately 40h while inference time varies depending on the
resolution used for the video renderer, however the 3DMM generation
process takes approximately 3 seconds for 100 frames (using 25 ddim
steps and on a batch of 25 samples). . Preprocessing (3DMM extraction,
WavLM features extraction) can also take a few second but can be done in
parallel. We use a batch size of $`64`$, $`500`$ diffusion steps with
the noise uniformly sampled with a linear scheduler and 8 attention head
for the Transformers and we have a learning rate of $`0.0001`$. Finally,
while our framework can generate motion of any length, this implies
large attention matrices and excessive memory usage. Therefore, given
the length of videos in the datasets used, we limit the length of audio
and 3DMM sequence to $`100`$ frames, which corresponds to $`4`$ seconds
of video at $`25fps`$. During training, we randomly select $`100`$
frames sequences within videos. During testing, we recursively generate
sequences of $`100`$ frames, in order to build the full video.
Specifically, to generate sequence $`k`$, we use the last generated
frame $`\hat{x}^{100}_{0}`$ from sequence $`k-1`$ as the condition on
the first pose $`x^{1}_{0}`$. Doing so, we ensure that the video remains
temporally coherent in spite of the multiple generations.

### 4.2 Evaluation protocol

We train the network pertained to lips in two stages. Firstly we train
it on the HDTF dataset Zhang et al. (2021), in order to leverage the
high quality and clarity of lip motion, and successively with the LRW
dataset Chung and Zisserman (2017), aiming to increase the diversity of
the data. We train the networks related to face and head pose on a
subset of the VoxCeleb2 dataset Chung et al. (2018). We did not use HDTF
and LRW due to limited facial expression and head pose data in those
datasets. For testing, we use another subset of the Voxceleb2 dataset
with unseen identities, as well as a subset of the CelebV-HQ dataset Zhu
et al. (2022). As there is no clear, comprehensive, and widely used
protocol for evaluating talking head generation on any dataset in the
SotA literature, we propose a new detailed protocol for the evaluation
on VoxCeleb2 and CelebV-HQ, as well as their preprocessing. This aims to
serve researchers in the community for evaluating talking head
generation, allowing them to directly compare with other methods.

#### 4.2.1 Datasets and preprocessing

W.r.t. VoxCeleb2 we first randomly select $`50,000`$ English language
samples from the dataset, corresponding to $`409`$ identities. We
preprocess this dataset, cropping the face for each frame and resizing
the crop to $`256\times 256`$. Then, we extract facial landmarks Bulat
and Tzimiropoulos (2017) and proceed to generate the corresponding 3DMM.
We extract audio features using WavLM Chen et al. (2022). After this
preprocessing, we have $`48,138`$ samples that correspond to $`387`$
identities. Finally, we randomly select $`38`$ subjects, in order to
obtain $`3931`$ samples as test set and dedicate the rest as training
set. The three other datasets are preprocessed in the same way. HDTF
yields $`393`$ long videos in English, LRW $`488,704`$ short word-level
videos. We select and preprocess $`5000`$ videos from CelebV-HQ, that
have been labeled as ”Talking”. We note that the quality of these labels
is low and selected videos can include no speech, a person outside the
frame talking or people wearing masks, as well as loud music or sound
effect covering the speech. For both VoxCeleb2 and HDTF, some sample are
removed (1862 for VoxCeleb2). These removed samples correspond to
videos, where we were not able to obtain consistent facial landmarks
across the videos, for the purpose of generating the 3DMM.

#### 4.2.2 Metrics

We evaluate Dimitra++ by computing standard metrics for talking head
generation. Specifically, F-LMD and M-LMD Chen et al. (2018); Ma et al.
(2023) evaluate the facial and mouth landmarks, respectively (68 and 20
landmarks extracted with dlib King (2009), respectively). Both metrics
compare landmarks pertained to generated sample and ground truth, and
compute the average Euclidean norm considering landmarks and frames. We
normalize the landmarks _w.r.t._ the head pose when evaluating F-LMD and
M-LMD using the Kabsch-Umeyama algorithm Umeyama (1991) between the
ground truth landmarks and the generated landmarks. This is done
independently for each frame of the sequence and allows us to remove the
influence of head pose translation and rotation when evaluating the
expression and lips motion. It also scale the data which is especially
important when evaluating Dreamtalk and Styletalk on VoxCeleb2 as the
methods change the viewpoint. Due to the large variations in head pose
in the VoxCeleb2 dataset, dlib King (2009) was sometimes unable to find
landmarks in the ground truth videos. In those cases the samples are
ignored for the two metrics. We employ the SyncNet Chung and Zisserman
(2017) distance and confidence score towards evaluating lip
synchronisation of generated video and audio. In addition we compute the
Fréchet Inception Distance (FID), commonly used to evaluate the image
quality in talking head generation methods. Additionally, as our model
generates head pose, we compare the average head displacement (AHD)
$`AHD=\frac{1}{n}\sum_{i=1}^{n}|x_{nose}^{1}-x_{nose}^{i}|`$, where
$`x_{nose}^{i}`$ is the nose edge landmark (number 30 in dlib King
(2009)) at frame $`i`$. The metric evaluates the level that head pose
changes compared to the original frame, the closer to the ground truth
value being the better. We note however that AHD may be influenced by
unrealistic jittery head motion. We also evaluate motion smoothness and
subject consistency using the corresponding metrics from VBench Huang
et al. (2024).

#### 4.2.3 Baselines.

We compare our framework to SotA methods StyleTalker Ma et al. (2023),
SadTalker Zhang et al. (2023), DreamTalk Ma et al. (2023), Wav2Lips
Prajwal et al. (2020), AniPortrait Wei et al. (2024) and EchoMimic
Zhiyuan et al. (2024). We also present results of an alternative version
of Dimitra++ called Dimitra. This version differs in that it relies on
phonemes, text and Wav2Vec features to encode speech. Wav2Lips is a
relatively old method but as recent literature still use it as a
baseline due to its results on lipsync metrics we follow their choice.
We note that StyleTalker and DreamTalk generate a video based on an
input facial image and an audio sequence by creating a 3DMM
representation similarly to Dimitra and Dimitra++. Deviating from our
model, StyleTalker and DreamTalk additionally require a head pose
sequence, as well as a ”style sequence” that captures the identity of
the speaker and speaking style. For the sake of fairness, in the scope
of generating talking heads only from audio and one image, we provide
StyleTalker and DreamTalk with each first frame of the 3DMM sequence as
”style sequence” and ”head pose sequence”. StyleTalker only employs a
phoneme representation for audio, whereas DreamTalk incorporates Wav2vec
features Baevski et al. (2020). As the StyleTalker-code associated to
their phoneme extractor is not publicly available, we convert the
phonemes used by Dimitra to their format as input. SadTalker accepts
audio and image as inputs towards generating talking head endowed with
head pose motion. AniPortait employs a representation of intermediate 2D
keypoints and allows for both, audio-driven and video-driven generation.
We utilize the audio-driven code provided by the authors. EchoMimic is a
recent approach that generates the entire face directly in the RGB space
using diffusion models. It can use facial landmark sequences as
condition to enhance generation quality. We utilize EchoMimic using only
audio as driving condition. Wav2Lips does not generate the entire face,
only the lip region, while requiring a real video, in order to adopt
from it head pose and expression. To stay within the bound of generating
videos based on a single image, we employ Wav2Lips on the first frame of
the video. The training code for StyleTalker, DreamTalk, SadTalker and
EchoMimic were not available, therefore we use pretrained weights, as
provided by the authors. These were obtained by training on a number of
datasets including VoxCeleb2. Hence, samples of our testing set might
include images of the training set of these methods. While AniPortrait
provides training code, the limited training protocol and very resource
intensive two-stage training led us to utilize pretrained weights
provided by the authors. Wav2Lips has made training code available;
however, we adhered to the protocol established by other studies Zhang
et al. (2023); Ma et al. (2023), where related network was not
retrained. We note that w.r.t. CelebV-HQ, Styletalk and Dimitra are
evaluated on a reduced number of videos (4040), due to the reliance of
both methods on phonemes, which were unavailable for non-English
language videos. Importantly, for a fair comparison all quantitative
analysis of Dimitra++ is performed on videos generated without using the
RestoreFormer module. We note however that, aside from FID, metrics were
not influenced by the visual improvement attributed to RestoreFormer.

### 4.3 Quantitative results

| Method                         | F-LMD$`\downarrow`$ | M-LMD$`\downarrow`$ | AHD$`\rightarrow`$ | $`sync_{dist}\downarrow`$ | $`sync_{conf}\uparrow`$ | FID $`\downarrow`$ | Subject consistency $`\uparrow`$ | Motion Smoothness $`\uparrow`$ |
| ------------------------------ | ------------------- | ------------------- | ------------------ | ------------------------- | ----------------------- | ------------------ | -------------------------------- | ------------------------------ |
| GT                             | \-                  | \-                  | 18.91              | 8.08                      | 5.80                    | \-                 | 95.21                            | 98.69                          |
| Wav2Lip Prajwal et al. (2020)  | 6.74                | 5.08                | 3.25               | 8.19                      | 6.76                    | 74.53              | 99.67                            | 99.74                          |
| StyleTalker Ma et al. (2023)   | 6.61                | 5.11                | 2.68               | 11.16                     | 3.24                    | 95.47              | 99.41                            | 99.71                          |
| SadTalker Zhang et al. (2023)  | 7.00                | 5.34                | 8.11               | 9.12                      | 5.28                    | 69.10              | 98.82                            | 99.55                          |
| DreamTalk Ma et al. (2023)     | 6.62                | 5.05                | 3.10               | 8.48                      | 5.64                    | 94.05              | 99.28                            | 99.66                          |
| AniPortraitWei et al. (2024)   | 6.85                | 5.53                | 11.15              | 11.73                     | 1.77                    | 78.82              | 98.09                            | 99.57                          |
| EchoMimicZhiyuan et al. (2024) | 6.60                | 4.99                | 18.75              | 10.86                     | 3.15                    | 73.04              | 96.60                            | 98.95                          |
| Dimitra                        | 5.72                | 4.40                | 17.40              | 9.43                      | 4.93                    | 71.14              | 96.09                            | 99.55                          |
| Dimitra++                      | 5.68                | 4.36                | 12.58              | 8.88                      | 5.22                    | 66.66              | 97.26                            | 99.55                          |

Table 1: Quantitative results pertained to the VoxCeleb2 dataset

We report in Tables 1 and 3 quantitative results pertained to the
datasets VoxCeleb2 and CelebV-HQ, respectively. We observe that Dimitra
and Dimitra++ outperform the SotA on both datasets. Regarding landmark
based metrics (F-LMD, M-LMD and AHD) our method outperforms the other
methods. This indicates that given an audio sequence, Dimitra++
generates a video that is most similar to the ground truth as opposed to
other methods _w.r.t._ lip motion, facial expression and head motion.
This result suggests that videos that we generate are more realistic.
This is supported by the user study 4.5. We notice however that
Dimitra++ achieves lower AHD than Dimitra, which corresponds to a more
stable generation with significantly fewer artifacts as indicated by our
qualitative results. We also observe that Styletalk and Dreamtalk obtain
very similar values despite the latter being much better qualitatively
as supported by our examples and user study. This indicates that even
with our normalisation the landmarks based metrics have some
limitations.

The results on Syncnet based metrics confirm results from the literature
that have stated that Wav2Lips obtains best Syncnet scores since
Wav2Lips is designed to optimize those scores in its discriminator and
do not properly reflect the quality of the method. This is highlighted
by the fact that Wav2Lips obtains scores much higher than the ground
truth on both datasets despite being worse than the other approaches on
the other metrics. We also observe very low results for AniPortrait
which are in line with other studies Zhiyuan et al. (2024) and shows the
limitations of AniPortrait audio-driven approach. Dimitra++ is better or
competitive with the other SotA methods. We note that there is a
discrepancy between qualitative (see Sec. 4.4) and lips synchronisation
(i.e., syncnet) results. It has been reported in the literature that
SyncNet scores have a low correlation with human preferences Zhang
et al. (2024) and are unstable Yaman et al. (2024). For example,
SadTalker obtains very good results _w.r.t._ syncnet distance and
confidence, however it only generates two states for the mouth, namely
open and closed. Intermediate mouth shapes corresponding to pronounced
sound are not generated.

Results on FID show that Dimitra++ provides the highest image quality of
all methods followed by Dimitra. We notice that despite generating only
the mouth area Wav2Lips achieve relatively low FID indicating that the
low quality of the mouth area hurts the global image quality, this is
supported by our user study.

Results on motion smoothness and subject consistency suggest that all
methods provide smooth motion and do not alter the identity of the
subject over time. However the results also highlight limitations of
these metrics, as all methods achieve higher value than the GT. In fact,
methods without head motion perform the best on these metrics, as they
do not account for lack of motion.

At present, our quantitative analysis highlights issues with the usual
metrics for talking head generation. These observations follow what has
already been observed in the literature Zhang et al. (2024); Yaman
et al. (2024) and unveil the necessity for novel and appropriate
metrics, aimed at assessing lip synchronization, expression, as well as
pose in talking head generation. For example, the current lip sync score
is limited to considering temporal synchronisation, whereas spatial
synchronization (represented by a continuous mouth shape) is challenging
and pertinent for realistic talking head videos.

We present in Table 2 inference time for generating a 30 second video.
We note that SadTalker, Aniportrait, Echomimic and Dimitra++ generate in
resolution $`512\times 512`$, whereas other methods in
$`256\times 256`$. We further note that Dimitra is the fastest among
$`512\times 512`$ methods and remains close to the best
$`256\times 256`$ method. The limitation of Dimitra++ w.r.t. speed is
associated to the video renderer, contributing to $`90\%`$ of generation
time. A faster and more powerful renderer will be necessary in future
work.

|             |                                          |
| ----------- | ---------------------------------------- |
| Method      | inference time in minutes $`\downarrow`$ |
| Wav2lips    | 1:24 \*                                  |
| StyleTalker | 1:19\*                                   |
| SadTalker   | 3:34                                     |
| Dreamtalk   | 0:58\*                                   |
| Aniportrait | 6:10                                     |
| Echomimic   | 2:11                                     |
| Dimitra ++  | 1:14                                     |

Table 2: Total inference time for generation of a 30s video with
resolution $`512\times 512`$. \* indicates methods that generate
resolution $`256\times 256`$.

| Method                         | F-LMD$`\downarrow`$ | M-LMD$`\downarrow`$ | AHD$`\rightarrow`$ | $`sync_{dist}\downarrow`$ | $`sync_{conf}\uparrow`$ | FID $`\downarrow`$ | Subject consistency $`\uparrow`$ | Motion Smoothness $`\uparrow`$ |
| ------------------------------ | ------------------- | ------------------- | ------------------ | ------------------------- | ----------------------- | ------------------ | -------------------------------- | ------------------------------ |
| GT                             | \-                  | \-                  | 24.28              | 8.71                      | 4.18                    | \-                 | 95.89                            | 99.35                          |
| Wav2Lip Prajwal et al. (2020)  | 5.50                | 4.29                | 4.73               | 6.63                      | 6.55                    | 78.95              | 99.68                            | 99.79                          |
| StyleTalkerMa et al. (2023)    | 4.81                | 3.81                | 4.11               | 10.28                     | 2.30                    | 75.67              | 99.65                            | 99.77                          |
| SadTalker Zhang et al. (2023)  | 5.19                | 4.28                | 8.56               | 9.65                      | 3.45                    | 75.13              | 98.87                            | 99.60                          |
| DreamTalkMa et al. (2023)      | 4.79                | 3.80                | 4.06               | 9.09                      | 3.19                    | 77.78              | 99.51                            | 99.73                          |
| AniPortraitWei et al. (2024)   | 5.13                | 4.14                | 12.13              | 11.20                     | 1.30                    | 69.98              | 98.50                            | 99.61                          |
| EchoMimicZhiyuan et al. (2024) | 4.42                | 3.55                | 13.41              | 9.54                      | 3.51                    | 99.29              | 97.76                            | 99.33                          |
| Dimitra                        | 4.31                | 3.39                | 18.08              | 9.70                      | 3.10                    | 67.48              | 96.96                            | 99.68                          |
| Dimitra++                      | 4.40                | 3.47                | 12.37              | 9.38                      | 3.55                    | 64.51              | 98.42                            | 99.68                          |

Table 3: Quantitative results pertained to the CelebV-HQ dataset

### 4.4 Qualitative results

![](arxiv-2511-22488--1eb6ab8bacda.figures/figure-3.webp)

Figure 3: Examples of generated samples pertained to the VoxCeleb2
dataset.

We present qualitative results pertained to the VoxCeleb2 dataset in
Figure 3 and pertained to the CVHQ dataset in Figure 4. We recommend to
refer to the html-file from our supplementary material (to be opened in
an internet browser). This file presents videos to support our claims
about the quality of videos generated by our method. We have created
mosaics of videos portraying from left to right, top row: ground truth,
Dimitra, Dimitra++; middle line Wav2Lips, Styletalk, Sadtalker; bottom
line: Dreamtalk, AniPortrait, EchoMimic. We provide a description of the
video below each of them. Videos were generated in the native resolution
supported each method ($`512\times 512`$ for AniPortrait EchoMimic and
Dimitra++ and $`256\times 256`$ for the others) and then stretched to
$`512\times 512`$ for methods with lower resolution when creating the
mosaic. Additional videos not related to paper figures can be found on
our project page¹¹ 1
[https://tashvikdhamija.github.io/dimitra/](https://tashvikdhamija.github.io/dimitra/).

Specifically, Dimitra++ generates coherent videos that well synchronize
with the ground truth, temporally and spatially. Also the results
_w.r.t._ on both datasets are convincing, despite our model not having
been trained CelebV-HQ at all and the lips model not having been trained
on VoxCeleb2, showcasing the generalization ability of our method. All
other methods comprise visual spatio-temporal synchronization errors.
While Wav2Lips produces high lip synchronization, the quality of the
generated mouth area appears highly blurry (most noticeable in the
videos), despite the fact that we already work in a setting of low
resolution ($`256\times 256`$). We also showcase that deviating from
other methods, SadTalker does not generate continuous mouth shapes, it
only generates an opened or closed mouth, sometimes failing to generate
a coherent mouth (Figure 4, right side). Despite these issues, SadTalker
obtains lip-sync scores similar to Dimitra++ in the quantitative
analysis, indicating the limitation of the metric.

![](arxiv-2511-22488--1eb6ab8bacda.figures/figure-4.webp)

Figure 4: Examples of generated samples of the CVHQ dataset.

We observe that our method generates expressive talking faces. While
SadTalker does not provide expression in generated results, StyleTalker
and DreamTalk do include facial expressions in generated videos.
However, they require a strong conditioning based on an additional real
”style sequence”. AniPortrait shows the worse lip-sync among all methods
while generating very noticeable artifacts especially around the mouth
region. This matches observations by other studies Zhiyuan et al.
(2024). Dimitra++, in contrast, generates a much more realistic mouth
area. EchoMimic fails spectacularly on VoxCeleb2 with eratic head motion
and expression as well as numerous artifacts which we believe come from
the inability of EchoMimic to deal with low quality data. On CelebV-HQ
however it is competitive with Dimitra++ with a few caveat. Our
experiment showed that Echomimic work very well when the face is big
enough in the original video and perfectly face the camera. However it
will start generating eratic motions if both conditions are not met. We
also notice that even in the best condition the model can fail and
generate frames lacking any kind of facial features (see Figure 4 left).
Qualitative results also show how Dimitra++ improves over Dimitra with
more accurate lip sync, less artifacts and higher quality generation.
While SadTalker does provide minor head pose motion, it is limited and
appears unnatural (potentially to avoid issues with the renderer).
Additionally, in our supplementary material, we present a comparison in
the context of very long video generation, with a sample of 5 minute
clip from the HDTF dataset. This sample is not included in the training
set of Dimitra++. For methods that did not natively support the
generation of long sequences (_i.e.,_ EchoMimic and AniPortrait), we
generated 10 sequences of 30 seconds each, which we then stitched
together afterwards. This experiment shows the ability of Dimitra++ in
being coherent, even in the challenging setting of long video
generation.

We present in Figure 5 a qualitative comparison against closed source
models using closed source datasets: EMO Tian et al. (2024), EMOPortrait
Drobyshev et al. (2024), VASA-1 Xu et al. (2024) CyberHost Lin et al.
(2025) and VLOGGER Corona et al. (2025). To perform these comparisons,
we take the audio and first frame of videos provided on the authors
project pages. We see that Dimitra++ remains competitive with these
approaches that use very large datasets and very heavy training. Videos
are available in our html-file.

![](arxiv-2511-22488--1eb6ab8bacda.figures/figure-5.webp)

Figure 5: Comparison with examples of closed source methods.

Additionally, we present Dimitra++ failure cases in Figure 6,
corresponding videos are also available in our html-file. The top rows
present a case where audio is very noisy (music, police siren and white
noise) which leads to incoherent lip sync. While Dimitra++ doesn’t need
perfectly clean audio speech, too much noise will drown the useful
information and lead to sub-optimal generation. This example also
highlight a common issue with the CelebV-HQ dataset: some speech comes
from a person outside the frame. In Figure 7 we illustrate the evolution
of the Syncnet confidence score as a function of SNR in audio. The
bottom rows show an example where half of the face is not visible in the
first frame leading to the generation of artifacts by the video renderer
when the head pose vary too much. In particular, the renderer
hallucinates glasses with a visible eye when the person is wearing
sunglasses. While Dimitra++ allows more freedom regarding the range of
original head poses _w.r.t_ EchoMimic, the renderer still limit that
range. We note that most dataset natively contain many samples with
large head pose changes, _e.g.,_ samples where the head pose varies by
more than 30° in yaw or pitch amount for $`30\%`$ of VoxCeleb2, $`26\%`$
of CelebV-HQ, however only $`5\%`$ of HDTF. Therefore we selected HDTF
for learning of lip motion. Additionally, the motion modeling model that
extracts 3DMM can fail in case that faces are not detected correctly in
a video frame, however with no impact on our generation. We remove
during training such samples, in order to ensure that the dataset is
clean. At the same time during inference and since Dimitra++ only
extracts a single frame, if the process fails, another identity image
must be provided.

![](arxiv-2511-22488--1eb6ab8bacda.figures/figure-6.webp)

Figure 6: Failure cases of Dimitra++ related to noisy audio (top) and
large head pose variation (bottom).

![](arxiv-2511-22488--1eb6ab8bacda.figures/figure-7.webp)

Figure 7: Syncnet values as a function of SNR values.

We observe that the ”style sequence” used by StyleTalker and DreamTalk
encodes identity features, appearing in the generated video. In case
that the sequence differs significantly from the original identity
image, identity features of the style sequence appear in the generated
video _e.g.,_ using a female style sequence on a male image, leading to
unrealistic motion. We present in Fig.8 (and in the corresponding video
in the html-file) an example of such behavior. Using Dreamtalk Ma et al.
(2023) and Styletalk Ma et al. (2023), we generate videos with the same
identity image and audio sequence, however changing the ”style sequence”
from a male subject to a female subject. We observe that both methods
keep the original identity, when using the male sequence, however not
when using the female sequence. We also notice that both methods deform
one of the eyes, when using the female sequence. This experiment shows
that, while style sequences work well when using adequate and selected
sequences, generating videos for unknown identities does not generalize
well. This indicates that facial expression should be generated from
another condition. We note that our method obtains the information about
expression from the identity image and audio sequence only.

![](arxiv-2511-22488--1eb6ab8bacda.figures/figure-8.webp)

Figure 8: Examples of generated samples by Styletalk and Dreamtalk using
different ”style sequences”.

### 4.5 User study

We conduct a user study to evaluate generated video quality. Towards
achieving fair evaluation, we display paired videos or generated by 7
approaches (Dimitra++, Styletalker, Wav2Lips, Sadtalker, Dreamtalk,
AniPortrait, EchoMimic) on the VoxCeleb2 and CelebV-HQ datasets and ask
20 human raters for each paired video the question ‘which clip is more
realistic and natural?’. Each video-pair contains a generated video from
our Dimitra++, as well as a video generated from Wav2lips, Styletalk,
Sadtalker, Dreamtalk, AniPortrait or EchoMimic.

| user preference (%)   | VoxCeleb2 | CelebV-HQ |
| --------------------- | --------- | --------- |
| Dimitra++/Wav2lips    | 91.7/8.3  | 88.3/11.7 |
| Dimitra++/Styletalk   | 88.3/11.7 | 95.0/5.0  |
| Dimitra++/Sadtalker   | 90.0/10.0 | 96.7/3.3  |
| Dimitra++/Dreamtalk   | 80.0/20.0 | 80.0/20.0 |
| Dimitra++/AniPortrait | 93.3/6.7  | 95.0/5.0  |
| Dimitra++/EchoMimic   | 85.0/15.0 | 68.3/31.7 |

Table 4: User study. We ask 20 human raters for their preferences w.r.t.
realism in a study on subjective video quality evaluation for the
VoxCeleb2 and CelebV-HQ datasets. Results suggest that videos generated
by Dimitra++ are consistently rated as more realistic than those of
other approaches.

Results suggest that videos generated by Dimitra++ are the most
realistic in comparison to other methods on both dataset, see Table 4.
This further strengthens our claim that some of the current metrics for
talking head generation are unfit. We notice a large gap between the
results of Echomimic on VoxCeleb2 and on CelebV-HQ highlighting the
issues we mentioned in Section 4.4 regarding the data quality needed for
EchoMimic to perform well.

### 4.6 Ablation study

We perform an ablation study, highlighting the effect of each
audio-feature on video generated by Dimitra and Dimitra++ _w.r.t._
landmark metrics. In Table 5, we indicate results for related
audio-feature configurations. We show in figure 9 the qualitative
results of each configuration used (better seen in the video provided in
the supplementary materials). We present results using only the Wav2Vec
features (W2V), as well as adding the text or phoneme as additional
inputs and then both, in order to obtain Dimitra. We also compare
Dimitra to an architecture using a single model to model lips motion,
facial expression and head pose jointly (Dimitra (single model)) instead
of three separate models. Finally, we compare these versions to
Dimitra++ architecture that only employs WavLM features as input. We
observe that utilizing additional conditions in addition to Wav2Vec
features, improves the quality of the generation, with text improving
more than phonemes. We believe this to be due to the fact that phonemes
contribute to fine-grained lip motion, whereas text improves expression
and head pose; leading to greater improvement in landmark-based metric.
The single model version of Dimitra achieves worse results than the one
with 3 separate models, confirming our architecture choice. This is due
to the fact that there is a scale difference between lips, expression
and head motion. Specifically, motion in the lip-area encompasses small
amplitude and high frequency, whereas head motion entails high amplitude
and low frequency. Due to this, the network is challenged in focusing on
smaller motion, _i.e., lip motion_, as improving related quality yields
smaller improvement of the loss function. Finally, the results of
Dimitra++ indicate that WavLM provides a more robust encoding for
speech, and the newly implemented training scheme demonstrates superior
performance. The performance increase of WavLM compared to Wav2Vec is
due to several factors. Firstly, while Wav2Vec is trained mainly to
perform audio speech recognition Baevski et al. (2020), WavLM is trained
for various task such as Phoneme Recognition, Emotion Recognition, and
Intent Classification Chen et al. (2022). WavLM has been shown to
outperform Wav2Vec on all these tasks Chen et al. (2022). This allows
WavLM to better capture local lip features (Phoneme Recognition), as
well as more global expression features (Emotion Recognition, Intent
Classification). Since Dimitra++ main condition constitute audio
features, Dimitra++ can leverage these improvements to generate better
lips and face motion. Additionally, WavLM has been shown to be more
resilient to noise, which is instrumental in sampling noisy audio.
Furthermore, the exclusion of text and phoneme inputs facilitates the
model’s applicability across various languages. Nevertheless, we note a
drop in head pose motion, which we attribute to a lower amplitude of
motions that reduce the artifacts produced in the final videos. The
qualitative evaluation supports quantitative results.

| Method                         | F-LMD$`\downarrow`$ | M-LMD$`\downarrow`$ | AHD$`\rightarrow`$ |
| ------------------------------ | ------------------- | ------------------- | ------------------ |
| GT                             | \-                  | \-                  | 18.91              |
| W2V                            | 6.16                | 4.62                | 14.95              |
| W2V + Phoneme                  | 6.06                | 4.55                | 13.52              |
| W2V + Text                     | 5.79                | 4.40                | 14.26              |
| Dimitra (single model)         | 6.15                | 4.63                | 15.13              |
| W2V + Text + Phoneme (Dimitra) | 5.72                | 4.40                | 16.50              |
| Dimitra ++                     | 5.68                | 4.36                | 12.58              |

Table 5: Ablation results w.r.t. the VoxCeleb2 dataset.

We also present a second ablation related specifically to the
architecture of the CMDT. We test several variations of CMDT including
different numbers of attention heads, removing the condition on the
first pose of the sequence and altering how we provide the audio
condition to the network. For the latter, we experiment three additional
variations, where instead of adding audio encoding before each
Transformer layer: 1. we perform cross attention between the audio and
the pose in the Transformer ($`c_{aud}`$ attention), 2. we only add
audio encoding once at the beginning of the CMDT ($`c_{aud}`$ add only
once) and 3. we concatenate the audio encoding to the pose encoding
($`c_{aud}`$ concatenate).

| Method                    | F-LMD$`\downarrow`$ | M-LMD$`\downarrow`$ | AHD$`\rightarrow`$ |
| ------------------------- | ------------------- | ------------------- | ------------------ |
| GT                        | \-                  | \-                  | 18.91              |
| 4 attention heads         | 5.95                | 4.53                | 13.41              |
| 16 attention heads        | 5.80                | 4.35                | 13.75              |
| $`c_{aud}`$ attention     | 6.23                | 4.75                | 13.78              |
| $`c_{aud}`$ add only once | 5.98                | 4.54                | 13.64              |
| $`c_{aud}`$ concatenate   | 6.02                | 4.59                | 13.09              |
| No pose conditioning      | 6.06                | 4.66                | 13.89              |
| Dimitra ++                | 5.68                | 4.36                | 12.58              |

Table 6: Ablation results w.r.t. the VoxCeleb2 dataset related to the
structure of the CMDT.

![](arxiv-2511-22488--1eb6ab8bacda.figures/figure-9.webp)

Figure 9: Examples of generated videos associated to the ablation study
pertained to the VoxCeleb2 dataset.

### 4.7 Limitations and societal impact

While our method generates highly realistic facial behavior, animating
facial images, Dimitra++ is limited in some cases. In case that head
pose differs largely from the source image, the generated video appears
noisy, due to the image renderer. An improved image renderer is able to
improve quality and resolve this limitation. While facial expression and
head pose are generated based on audio data and reference input image,
Dimitra++ does not allow for further control. A possible way forward has
to do with allowing for an additional input, _e.g.,_ emotion-condition
based on script and audio. Another limitation of Dimitra++ is the
reliance on 3DMM, which enables faster inference, however reducing the
expressiveness. It is for example unable to adequately process extreme
expression. Future work will investigate alternative approaches, while
placing an emphasis on speed to quality trade-offt. Finally, while we
are able to generate videos of any length using recursively the small
size of each sequence ($`100`$ frames), this might cause minor
discontinuities. We acknowledge that our method could be used to
generate _i.e.,_ by coupling it with voice cloning methods. However, we
are able to use our research on talking head generation, in order to
improve DeepFake detection. Moreover, when releasing the model, steps
will be taken to prevent misuse _e.g.,_ using watermarks.

## 5 Conclusions

In this work, we introduced a new approach, referred to as Dimitra++.
Dimitra++ is streamlined to generate talking head videos based on a
reference facial image and an audio-speech sequence. Deviating from
previous models, Dimitra++ endows the reference image with lip motion
associated to the audio, as well as with learned facial expression and
head pose. Our qualitative and quantitative results showcase superiority
_w.r.t._ SotA on two widely used datasets, due to reliable lip
synchronization and expressiveness in our generated videos. By
extracting powerful audio features and modeling each aspect of the
talking head separately, Dimitra++ improves the quality of generated
facial expression and head pose motion. Generating global and local head
motion from only two inputs (identity image and audio sequence) renders
our model more efficient and prompt than previous approaches. Dimitra++
is able to generate realistic videos, animating subjects outside of the
original training data. Future work will focus on learning
representations and generating the entire upper body including
articulated hand gestures. Full model code, preprocessing code and
training - testing split will be available in the release of our code.

## 6 Data availability statement

All datasets used are publicly available and can be found on their
corresponding websites. Our code and models are available on our github
page
[https://tashvikdhamija.github.io/dimitra/](https://tashvikdhamija.github.io/dimitra/).

## References

- Siarohin et al. (2019) Siarohin, A., Lathuilière, S., Tulyakov, S.,
  Ricci, E., Sebe, N.: First order motion model for image animation. In:
  Proceedings of NeurIPS (2019)
- Wang et al. (2022) Wang, Y., Yang, D., Bremond, F., Dantcheva, A.:
  Latent image animator: Learning to animate images via latent space
  navigation. In: Proceedings of ICLR (2022)
- Zhao and Zhang (2022) Zhao, J., Zhang, H.: Thin-plate spline motion
  model for image animation. In: Proceedings of CVPR (2022)
- Siarohin et al. (2021) Siarohin, A., Woodford, O., Ren, J., Chai, M.,
  Tulyakov, S.: Motion representations for articulated animation. In:
  Proceedings of CVPR (2021)
- Hong et al. (2022) Hong, F.-T., Zhang, L., Shen, L., Xu, D.:
  Depth-aware generative adversarial network for talking head video
  generation. In: Proceedings of CVPR (2022)
- Guo et al. (2021) Guo, Y., Chen, K., Liang, S., Liu, Y., Bao, H.,
  Zhang, J.: Ad-nerf: Audio driven neural radiance fields for talking
  head synthesis. In: Proceedings of ICCV (2021)
- Prajwal et al. (2020) Prajwal, K.R., Mukhopadhyay, R., Namboodiri,
  V.P., Jawahar, C.V.: A lip sync expert is all you need for speech to
  lip generation in the wild. In: Proceedings of ACM Multimedia (2020)
- Guan et al. (2023) Guan, J., Zhang, Z., Zhou, H., HU, T., Wang, K.,
  He, D., Feng, H., Liu, J., Ding, E., Liu, Z., Wang, J.: Stylesync:
  High-fidelity generalized and personalized lip sync in style-based
  generator. In: Proceedings of CVPR (2023)
- Ma et al. (2023) Ma, Y., Wang, S., Hu, Z., Fan, C., Lv, T., Ding, Y.,
  Deng, Z., Yu, X.: Styletalk: One-shot talking head generation with
  controllable speaking styles. In: Proceedings of AAAI (2023)
- Ye et al. (2024) Ye, Z., Zhong, T., Ren, Y., Yang, J., Li, W., Huang,
  J., Jiang, Z., He, J., Huang, R., Liu, J., Zhang, C., Yin, X., MA, Z.,
  Zhao, Z.: Real3d-portrait: One-shot realistic 3d talking portrait
  synthesis. In: Proceedings of ICLR (2024)
- Deng et al. (2019) Deng, Y., Yang, J., Xu, S., Chen, D., Jia, Y.,
  Tong, X.: Accurate 3d face reconstruction with weakly-supervised
  learning: From single image to image set. In: Proceedings of
  CVPRW (2019)
- Oorloff and Yacoob (2023) Oorloff, T., Yacoob, Y.: Expressive talking
  head video encoding in stylegan2 latent space. In: Proceedings of
  ICCVW (2023)
- Bounareli et al. (2023) Bounareli, S., Tzelepis, C., Argyriou, V.,
  Patras, I., Tzimiropoulos, G.: Hyperreenact: One-shot reenactment via
  jointly learning to refine and retarget faces. In: Proceedings
  ICCV (2023)
- Tao et al. (2023) Tao, J., Gu, S., Li, W., Duan, L.: Learning motion
  refinement for unsupervised face animation. In: Proceedings of
  NeurIPS (2023)
- Ni et al. (2023) Ni, H., Shi, C., Li, K., Huang, S.X., Min, M.R.:
  Conditional image-to-video generation with latent flow diffusion
  models. In: Proceedings of CVPR (2023)
- Pang et al. (2023) Pang, Y., Zhang, Y., Quan, W., Fan, Y., Cun, X.,
  Shan, Y., Yan, D.-M.: Dpe: Disentanglement of pose and expression for
  general video portrait editing. In: Proceedings of CVPR (2023)
- Ji et al. (2021) Ji, X., Zhou, H., Wang, K., Wu, W., Loy, C.C., Cao,
  X., Xu, F.: Audio-driven emotional video portraits. In: Proceedings of
  CVPR (2021)
- Fried et al. (2019) Fried, O., Tewari, A., Zollhöfer, M., Finkelstein,
  A., Shechtman, E., Goldman, D.B., Genova, K., Jin, Z., Theobalt, C.,
  Agrawala, M.: Text-based editing of talking-head video. ACM
  Transaction on Graphics (2019)
- Zhou et al. (2021) Zhou, H., Sun, Y., Wu, W., Loy, C.C., Wang, X.,
  Liu, Z.: Pose-controllable talking face generation by implicitly
  modularized audio-visual representation. In: Proceedings of
  CVPR (2021)
- Wang et al. (2023) Wang, D., Deng, Y., Yin, Z., Shum, H.-Y., Wang, B.:
  Progressive disentangled representation learning for fine-grained
  controllable talking head synthesis. In: Proceedings of CVPR (2023)
- Gururani et al. (2023) Gururani, S., Mallya, A., Wang, T.-C., Valle,
  R., Liu, M.-Y.: Space: Speech-driven portrait animation with
  controllable expression. In: Proceedings of CVPR (2023)
- Suzhen et al. (2021) Suzhen, W., Lincheng, L., Yu, D., Changjie, F.,
  Xin, Y.: Audio2head: Audio-driven one-shot talking-head generation
  with natural head motion. In: Proceedings of IJCAI (2021)
- Zhang et al. (2023) Zhang, W., Cun, X., Wang, X., Zhang, Y., Shen, X.,
  Guo, Y., Shan, Y., Wang, F.: Sadtalker: Learning realistic 3d motion
  coefficients for stylized audio-driven single image talking face
  animation. In: Proceedings of CVPR (2023)
- Zhang et al. (2021) Zhang, Z., Li, L., Ding, Y., Fan, C.: Flow-guided
  one-shot talking face generation with a high-resolution audio-visual
  dataset. In: Proceedings of CVPR (2021)
- Thies et al. (2020) Thies, J., Elgharib, M., Tewari, A., Theobalt, C.,
  Nießner, M.: Neural voice puppetry: Audio-driven facial reenactment.
  Proceedings of ECCV (2020)
- Zhou et al. (2020) Zhou, Y., Han, X., Shechtman, E., Echevarria, J.,
  Kalogerakis, E., Li, D.: Makelttalk: speaker-aware talking-head
  animation. ACM Transaction Graphics (2020)
- Yu et al. (2023) Yu, Z., Yin, Z., Zhou, D., Wang, D., Wong, F., Wang,
  B.: Talking head generation with probabilistic audio-to-visual
  diffusion priors. In: Proceedings of ICCV (2023)
- Wei et al. (2024) Wei, H., Yang, Z., Wang, Z.: Aniportrait:
  Audio-driven synthesis of photorealistic portrait animation. arXiv
  preprint arXiv:2403.17694 (2024)
- Zhiyuan et al. (2024) Zhiyuan, C., Jiajiong, C., Zhiquan, C., Yuming,
  L., Chenguang, M.: Echomimic: Lifelike audio-driven portrait
  animations through editable landmark conditioning. In: Proceedings of
  AAAI (2024)
- Thambiraja et al. (2023) Thambiraja, B., Habibie, I., Aliakbarian, S.,
  Cosker, D., Theobalt, C., Thies, J.: Imitator: Personalized
  speech-driven 3d facial animation. In: Proceedings of ICCV (2023)
- Ye et al. (2025) Ye, Z., Zhang, L.-G., Zeng, D., Lu, Q., Jiang, N.:
  Realistic real-time talking head synthesis with grid encoding and
  progressive conditioning. In: Proceedings of ICASSP (2025)
- Nocentini et al. (2024) Nocentini, F., Besnier, T., Ferrari, C.,
  Arguillere, S., Berretti, S., Daoudi, M.: Scantalk: 3d talking heads
  from unregistered scans. In: Proceedings of the European Conference on
  Computer Vision (ECCV) (2024)
- Ye et al. (2023a) Ye, Z., Jiang, Z., Ren, Y., Liu, J., He, J., Zhao,
  Z.: Geneface: Generalized and high-fidelity audio-driven 3d talking
  face synthesis. In: Proceedings of ICLR (2023)
- Ye et al. (2023b) Ye, Z., He, J., Jiang, Z., Huang, R., Huang, J.,
  Liu, J., Ren, Y., Yin, X., Ma, Z., Zhao, Z.: Geneface++: Generalized
  and stable real-time audio-driven 3d talking face generation. arXiv
  preprint arXiv:2305.00787 (2023)
- Ma et al. (2023) Ma, Y., Zhang, S., Wang, J., Wang, X., Zhang, Y.,
  Deng, Z.: Dreamtalk: When expressive talking head generation meets
  diffusion probabilistic models. arXiv preprint arXiv:2312.09767 (2023)
- Baevski et al. (2020) Baevski, A., Zhou, Y., Mohamed, A., Auli, M.:
  wav2vec 2.0: A framework for self-supervised learning of speech
  representations. In: Proceedings of NeurIPS (2020)
- Sohl-Dickstein et al. (2015) Sohl-Dickstein, J., Weiss, E.,
  Maheswaranathan, N., Ganguli, S.: Deep unsupervised learning using
  nonequilibrium thermodynamics. In: Proceedings of ICML (2015)
- Ho et al. (2020) Ho, J., Jain, A., Abbeel, P.: Denoising diffusion
  probabilistic models. In: Proceedings of NeurIPS (2020)
- Zhou et al. (2023) Zhou, Y., Liu, B., Zhu, Y., Yang, X., Chen, C., Xu,
  J.: Shifted diffusion for text-to-image generation. In: Proceedings of
  CVPR (2023)
- Yu and Chien (2025) Yu, H.-C., Chien, J.-T.: Attention disentanglement
  for semantic diffusion modeling in text-to-image generation. In:
  Proceedings of ICASSP (2025)
- Hoogeboom et al. (2022) Hoogeboom, E., Satorras, V.G., Vignac, C.,
  Welling, M.: Equivariant diffusion for molecule generation in 3D. In:
  Proceedings of ICML (2022)
- Harvey et al. (2022) Harvey, W., Naderiparizi, S., Masrani, V.,
  Weilbach, C., Wood, F.: Flexible diffusion modeling of long videos.
  In: Proceedings of NeurIPS (2022)
- Wu et al. (2023) Wu, J.Z., Ge, Y., Wang, X., Lei, S.W., Gu, Y., Shi,
  Y., Hsu, W., Shan, Y., Qie, X., Shou, M.Z.: Tune-a-video: One-shot
  tuning of image diffusion models for text-to-video generation. In:
  Proceedings of ICCV (2023)
- Zhang et al. (2025) Zhang, Y., Liu, Y., Xia, B., Peng, B., Yan, Z.,
  Lo, E., Jia, J.: Magic mirror: Id-preserved video generation in video
  diffusion transformers. arXiv preprint arXiv:2501.03931 (2025)
- Lin et al. (2025) Lin, S., Xia, X., Ren, Y., Yang, C., Xiao, X.,
  Jiang, L.: Diffusion adversarial post-training for one-step video
  generation. arXiv preprint arXiv:2501.08316 (2025)
- Huang et al. (2023) Huang, Z., Chan, K.C., Jiang, Y., Liu, Z.:
  Collaborative diffusion for multi-modal face generation and editing.
  In: Proceedings of CVPR (2023)
- Kim et al. (2023) Kim, M., Liu, F., Jain, A., Liu, X.: Dcface:
  Synthetic face generation with dual condition diffusion model. In:
  Proceedings of CVPR (2023)
- Song et al. (2025) Song, W., Ye, Z., Sun, M., Hou, X., Li, S., Hao,
  A.: Attridiffuser: Adversarially enhanced diffusion model for
  text-to-facial attribute image synthesis. Pattern Recognition (2025)
- Stypułkowski et al. (2024) Stypułkowski, M., Vougioukas, K., He, S.,
  Zieba, M., Petridis, S., Pantic, M.: Diffused heads: Diffusion models
  beat gans on talking-face generation. In: Proceedings of WACV (2024)
- Du et al. (2023) Du, C., Chen, Q., He, T., Tan, X., Chen, X., Yu, K.,
  Zhao, S., Bian, J.: Dae-talker: High fidelity speech-driven talking
  face generation with diffusion autoencoder. In: Proceedings of ACM
  Multimedia (2023)
- Li et al. (2017) Li, T., Bolkart, T., Black, M.J., Li, H., Romero, J.:
  Learning a model of facial shape and expression from 4D scans.
  Proceedings of SIGGRAPH Asia) (2017)
- Saharia et al. (2022) Saharia, C., Chan, W., Saxena, S., Li, L.,
  Whang, J., Denton, E.L., Ghasemipour, K., Gontijo Lopes, R.,
  Karagol Ayan, B., Salimans, T., et al.: Photorealistic text-to-image
  diffusion models with deep language understanding. In: Proceedings of
  NeurIPS (2022)
- Singer et al. (2023) Singer, U., Polyak, A., Hayes, T., Yin, X., An,
  J., Zhang, S., Hu, Q., Yang, H., Ashual, O., Gafni, O., Parikh, D.,
  Gupta, S., Taigman, Y.: Make-a-video: Text-to-video generation without
  text-video data. In: Proceedings of ICLR (2023)
- Tevet et al. (2023) Tevet, G., Raab, S., Gordon, B., Shafir, Y.,
  Cohen-or, D., Bermano, A.H.: Human motion diffusion model. In:
  Proceedings of ICLR (2023)
- Ramesh et al. (2022) Ramesh, A., Dhariwal, P., Nichol, A., Chu, C.,
  Chen, M.: Hierarchical text-conditional image generation with clip
  latents. arXiv preprint arXiv:2204.06125 (2022)
- Chen et al. (2022) Chen, S., Wang, C., Chen, Z., Wu, Y., Liu, S.,
  Chen, Z., Li, J., Kanda, N., Yoshioka, T., Xiao, X., et al.: Wavlm:
  Large-scale self-supervised pre-training for full stack speech
  processing. IEEE Journal of Selected Topics in Signal
  Processing (2022)
- Shen et al. (2021) Shen, Z., Zhang, M., Zhao, H., Yi, S., Li, H.:
  Efficient attention: Attention with linear complexities. In:
  Proceedings of WACV (2021)
- Ren et al. (2021) Ren, Y., Li, G., Chen, Y., Li, T.H., Liu, S.:
  Pirenderer: Controllable portrait image generation via semantic neural
  rendering. In: Proceedings of ICCV (2021)
- Wang et al. (2023) Wang, Z., Zhang, J., Chen, T., Wang, W., Luo, P.:
  Restoreformer++: Towards real-world blind face restoration from
  undegraded key-value pairs. IEEE Transactions on Pattern Analysis and
  Machine Intelligence (2023)
- Zhang et al. (2021) Zhang, Z., Li, L., Ding, Y., Fan, C.: Flow-guided
  one-shot talking face generation with a high-resolution audio-visual
  dataset. In: Proceedings of CVPR (2021)
- Chung and Zisserman (2017) Chung, J.S., Zisserman, A.: Lip reading in
  the wild. In: Proceedings of ACCV (2017)
- Chung et al. (2018) Chung, J.S., Nagrani, A., Zisserman, A.:
  Voxceleb2: Deep speaker recognition. In: Proceedings of
  INTERSPEECH (2018)
- Zhu et al. (2022) Zhu, H., Wu, W., Zhu, W., Jiang, L., Tang, S.,
  Zhang, L., Liu, Z., Loy, C.C.: CelebV-HQ: A large-scale video facial
  attributes dataset. In: Proceedings of ECCV (2022)
- Bulat and Tzimiropoulos (2017) Bulat, A., Tzimiropoulos, G.: How far
  are we from solving the 2d & 3d face alignment problem? (and a dataset
  of 230,000 3d facial landmarks). In: Proceedings of ICCV (2017)
- Chen et al. (2018) Chen, L., Li, Z., Maddox, R.K., Duan, Z., Xu, C.:
  Lip movements generation at a glance. In: Proceedings ECCV (2018)
- King (2009) King, D.E.: Dlib-ml: A machine learning toolkit. Journal
  of Machine Learning Research (2009)
- Umeyama (1991) Umeyama, S.: Least-squares estimation of transformation
  parameters between two point patterns. IEEE Transactions on Pattern
  Analysis and Machine Intelligence (1991)
- Chung and Zisserman (2017) Chung, J.S., Zisserman, A.: Out of time:
  automated lip sync in the wild. In: Proceedings of ACCV (2017)
- Huang et al. (2024) Huang, Z., He, Y., Yu, J., Zhang, F., Si, C.,
  Jiang, Y., Zhang, Y., Wu, T., Jin, Q., Chanpaisit, N., Wang, Y., Chen,
  X., Wang, L., Lin, D., Qiao, Y., Liu, Z.: VBench: Comprehensive
  benchmark suite for video generative models. In: Proceedings
  CVPR (2024)
- Zhang et al. (2024) Zhang, W., Zhu, C., Gao, J., Yan, Y., Zhai, G.,
  Yang, X.: A comparative study of perceptual quality metrics for
  audio-driven talking head videos. In: Proceedings of ICIP (2024)
- Yaman et al. (2024) Yaman, D., Eyiokur, F.I., Bärmann, L., Ekenel,
  H.K., Waibel, A.: Audio-driven talking face generation with stabilized
  synchronization loss. In: Proceedings of ECCV (2024)
- Tian et al. (2024) Tian, L., Wang, Q., Zhang, B., Bo, L.: Emo: Emote
  portrait alive generating expressive portrait videos with audio2video
  diffusion model under weak conditions. In: Proceedings of ECCV (2024)
- Drobyshev et al. (2024) Drobyshev, N., Casademunt, A.B., Vougioukas,
  K., Landgraf, Z., Petridis, S., Pantic, M.: Emoportraits:
  Emotion-enhanced multimodal one-shot head avatars. In: Proceedings of
  CVPR (2024)
- Xu et al. (2024) Xu, S., Chen, G., Guo, Y.-X., Yang, J., Li, C., Zang,
  Z., Zhang, Y., Tong, X., Guo, B.: Vasa-1: Lifelike audio-driven
  talking faces generated in real time. Proceedings of NeurIPS (2024)
- Lin et al. (2025) Lin, G., Jiang, J., Liang, C., Zhong, T., Yang, J.,
  Zheng, Z., Zheng, Y.: Cyberhost: A one-stage diffusion framework for
  audio-driven talking body generation. In: Proceedings of ICLR (2025)
- Corona et al. (2025) Corona, E., Zanfir, A., Bazavan, E.G.,
  Kolotouros, N., Alldieck, T., Sminchisescu, C.: Vlogger: Multimodal
  diffusion for embodied avatar synthesis. In: Proceedings of
  CVPR (2025)
