"""Author-constructed 60-item reference set for the live eval (known papers; ground truth from their abstracts).
Writes eval/dataset.jsonl. Items: 30 SUPPORTED, 20 NOT_SUPPORTED, 10 NOT_FOUND."""
import json
from pathlib import Path

P = {
 "vaswani": ("Attention is all you need", ["Vaswani","Shazeer","Parmar"], 2017, "Vaswani, A., Shazeer, N., Parmar, N., et al. (2017). Attention is all you need. NeurIPS 30."),
 "bert": ("BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding", ["Devlin","Chang","Lee"], 2019, "Devlin, J., Chang, M., Lee, K., & Toutanova, K. (2019). BERT: Pre-training of deep bidirectional transformers for language understanding. NAACL."),
 "resnet": ("Deep Residual Learning for Image Recognition", ["He","Zhang","Ren"], 2016, "He, K., Zhang, X., Ren, S., & Sun, J. (2016). Deep residual learning for image recognition. CVPR."),
 "adam": ("Adam: A Method for Stochastic Optimization", ["Kingma","Ba"], 2015, "Kingma, D. P., & Ba, J. (2015). Adam: A method for stochastic optimization. ICLR."),
 "gan": ("Generative Adversarial Nets", ["Goodfellow","Pouget-Abadie","Mirza"], 2014, "Goodfellow, I., et al. (2014). Generative adversarial nets. NeurIPS 27."),
 "gpt3": ("Language Models are Few-Shot Learners", ["Brown","Mann","Ryder"], 2020, "Brown, T., et al. (2020). Language models are few-shot learners. NeurIPS 33."),
 "dropout": ("Dropout: A Simple Way to Prevent Neural Networks from Overfitting", ["Srivastava","Hinton","Krizhevsky"], 2014, "Srivastava, N., Hinton, G., Krizhevsky, A., Sutskever, I., & Salakhutdinov, R. (2014). Dropout: A simple way to prevent neural networks from overfitting. JMLR 15, 1929-1958."),
 "batchnorm": ("Batch Normalization: Accelerating Deep Network Training by Reducing Internal Covariate Shift", ["Ioffe","Szegedy"], 2015, "Ioffe, S., & Szegedy, C. (2015). Batch normalization: Accelerating deep network training by reducing internal covariate shift. ICML."),
 "w2v": ("Efficient Estimation of Word Representations in Vector Space", ["Mikolov","Chen","Corrado"], 2013, "Mikolov, T., Chen, K., Corrado, G., & Dean, J. (2013). Efficient estimation of word representations in vector space. arXiv:1301.3781."),
 "alphago": ("Mastering the game of Go with deep neural networks and tree search", ["Silver","Huang","Maddison"], 2016, "Silver, D., et al. (2016). Mastering the game of Go with deep neural networks and tree search. Nature, 529, 484-489."),
 "cas9": ("A Programmable Dual-RNA-Guided DNA Endonuclease in Adaptive Bacterial Immunity", ["Jinek","Chylinski","Fonfara"], 2012, "Jinek, M., et al. (2012). A programmable dual-RNA-guided DNA endonuclease in adaptive bacterial immunity. Science, 337, 816-821."),
 "dl": ("Deep learning", ["LeCun","Bengio","Hinton"], 2015, "LeCun, Y., Bengio, Y., & Hinton, G. (2015). Deep learning. Nature, 521, 436-444."),
 "alexnet": ("ImageNet classification with deep convolutional neural networks", ["Krizhevsky","Sutskever","Hinton"], 2012, "Krizhevsky, A., Sutskever, I., & Hinton, G. E. (2012). ImageNet classification with deep convolutional neural networks. NeurIPS 25."),
 "lstm": ("Long Short-Term Memory", ["Hochreiter","Schmidhuber"], 1997, "Hochreiter, S., & Schmidhuber, J. (1997). Long short-term memory. Neural Computation, 9(8), 1735-1780."),
 "ddpm": ("Denoising Diffusion Probabilistic Models", ["Ho","Jain","Abbeel"], 2020, "Ho, J., Jain, A., & Abbeel, P. (2020). Denoising diffusion probabilistic models. NeurIPS 33."),
}
S = {  # two supported claims per paper
 "vaswani": ["The Transformer is a network architecture based solely on attention mechanisms, dispensing with recurrence and convolutions.", "The Transformer reached 28.4 BLEU on the WMT 2014 English-to-German translation task."],
 "bert": ["BERT pre-trains deep bidirectional representations from unlabeled text.", "BERT can be fine-tuned with just one additional output layer to build state-of-the-art models for tasks such as question answering."],
 "resnet": ["Residual networks are easier to optimize and gain accuracy from considerably increased depth.", "An ensemble of residual nets achieved 3.57% error on the ImageNet test set."],
 "adam": ["Adam is a first-order gradient-based optimizer built on adaptive estimates of lower-order moments.", "Adam is computationally efficient and has little memory requirement."],
 "gan": ["Generative adversarial nets train a generative model and a discriminative model simultaneously in an adversarial process.", "In the space of arbitrary functions a unique solution exists in which the generator recovers the training data distribution."],
 "gpt3": ["GPT-3 is an autoregressive language model with 175 billion parameters.", "GPT-3 is applied to tasks without any gradient updates or fine-tuning."],
 "dropout": ["Dropout randomly drops units from a neural network during training to reduce overfitting.", "Dropout improves performance on supervised learning tasks in vision, speech recognition and document classification."],
 "batchnorm": ["Batch normalization allows much higher learning rates and less careful parameter initialization.", "Batch normalization addresses internal covariate shift by normalizing layer inputs for each training mini-batch."],
 "w2v": ["The paper proposes new architectures for computing continuous vector representations of words from very large data sets.", "The proposed models achieve large improvements in word-similarity accuracy at much lower computational cost."],
 "alphago": ["AlphaGo uses value networks to evaluate board positions and policy networks to select moves.", "AlphaGo defeated the human European Go champion by 5 games to 0."],
 "cas9": ["The Cas9 endonuclease is directed to cleave site-specific DNA by a dual-RNA structure of crRNA and tracrRNA.", "A single-guide RNA chimera can direct Cas9 to cleave site-specific DNA, suggesting a programmable genome-editing tool."],
 "dl": ["Deep learning uses models with multiple processing layers to learn representations of data at multiple levels of abstraction.", "Deep convolutional nets brought breakthroughs in processing images, video, speech and audio."],
 "alexnet": ["The network was trained on 1.2 million high-resolution images in 1000 classes and reached top-1 and top-5 error rates of 37.5% and 17.0%.", "The neural network has 60 million parameters and 650,000 neurons."],
 "lstm": ["LSTM enforces constant error flow through constant error carousels.", "LSTM can bridge time lags in excess of 1000 discrete time steps."],
 "ddpm": ["Diffusion probabilistic models are connected to denoising score matching with Langevin dynamics.", "The model obtained an FID score of 3.17 on unconditional CIFAR10."],
}
W = {  # claims the abstract does not support (or contradicts); first for every paper, second for 5 papers
 "vaswani": ["The Transformer relies on recurrent layers combined with attention to achieve its translation results.", "The Transformer was evaluated only on image classification benchmarks."],
 "bert": ["BERT is a unidirectional left-to-right language model.", "BERT requires a new task-specific architecture to be designed for each downstream task."],
 "resnet": ["Residual learning showed that deeper networks inevitably perform worse than shallow ones.", None],
 "adam": ["Adam requires computing second-order Hessian information at every step.", None],
 "gan": ["GAN training relies on Markov chains for sampling.", None],
 "gpt3": ["GPT-3 has 1.5 billion parameters.", "GPT-3 needs task-specific fine-tuning on thousands of examples to perform well."],
 "dropout": ["Dropout was found to increase overfitting in large networks.", None],
 "batchnorm": ["Batch normalization requires much lower learning rates than networks without it.", None],
 "w2v": ["The paper proposes character-level convolutional networks for machine translation.", "The authors report that training took several months on a large GPU cluster."],
 "alphago": ["AlphaGo was trained exclusively by supervised learning from human expert games.", None],
 "cas9": ["The study demonstrated Cas9 cutting RNA targets inside human cells.", None],
 "dl": ["Deep learning is described as relying on hand-engineered features.", None],
 "alexnet": ["The network has only about 60,000 parameters.", None],
 "lstm": ["LSTM is a convolutional architecture for image recognition.", "The paper concludes that recurrent networks cannot learn long time lags."],
 "ddpm": ["The model was evaluated only on text generation tasks.", None],
}
FAKE = [
 ("Adaptive spectral gating in sparse transformers", ["Hartmann","Okoye"], 2018, "Hartmann, L., & Okoye, B. (2018). Adaptive spectral gating in sparse transformers. Journal of Computational Linguistics Research, 14(2), 233-251.", "Spectral gating makes sparse transformers 40% faster at inference."),
 ("Sleep fragmentation and long-term memory consolidation in adults", ["Rivera","Chen"], 2019, "Rivera, M., & Chen, L. (2019). Sleep fragmentation and long-term memory consolidation in adults. Journal of Imaginary Neuroscience, 12(3), 45-60.", "Short sleep improves long-term memory recall by 80 percent."),
 ("Mycelial networks as distributed compute substrates", ["Valdés","Nakamura"], 2021, "Valdés, P., & Nakamura, H. (2021). Mycelial networks as distributed compute substrates. Fungal Informatics, 3(1), 12-29.", "Mycelial networks can solve shortest-path problems faster than silicon."),
 ("Retrieval-free scaling laws for bilingual tutoring models", ["Osei","Lindqvist"], 2022, "Osei, K., & Lindqvist, A. (2022). Retrieval-free scaling laws for bilingual tutoring models. Proceedings of the Learning Systems Workshop, 88-97.", "Bilingual tutoring models obey a single power-law scaling curve."),
 ("Urban heat islands and cognitive decline: a 12-country cohort", ["Marchetti","Adeyemi"], 2020, "Marchetti, G., & Adeyemi, T. (2020). Urban heat islands and cognitive decline: A 12-country cohort. Lancet Urban Health Reports, 5(4), 301-318.", "Living in urban heat islands doubles the rate of cognitive decline."),
 ("Quantum annealing for essay grading", ["Brandt","Iyer"], 2017, "Brandt, S., & Iyer, R. (2017). Quantum annealing for essay grading. Transactions on Educational Quantum Computing, 2(2), 77-90.", "Quantum annealing grades essays more accurately than human markers."),
 ("Gut microbiome diversity predicts examination performance in first-year students", ["Kowalski","Mbeki"], 2023, "Kowalski, J., & Mbeki, N. (2023). Gut microbiome diversity predicts examination performance in first-year students. Journal of Academic Microbiology, 9(1), 5-19.", "Higher gut microbiome diversity predicts better exam scores."),
 ("Federated prompt tuning for low-resource speech models", ["Tanaka","Haddad"], 2024, "Tanaka, Y., & Haddad, R. (2024). Federated prompt tuning for low-resource speech models. Journal of Distributed Speech Processing, 7(2), 140-158.", "Federated prompt tuning removes the need for any labelled speech data."),
 ("The cost of citations: an economic model of academic fraud", ["Petrova","Lundgren"], 2016, "Petrova, I., & Lundgren, E. (2016). The cost of citations: An economic model of academic fraud. Review of Scholarly Economics, 21(3), 410-432.", "Academic fraud falls by 60% when journals require DOIs."),
 ("Coral reef acoustics as an early-warning signal for bleaching", ["Santos","Whitfield"], 2022, "Santos, R., & Whitfield, D. (2022). Coral reef acoustics as an early-warning signal for bleaching. Marine Signal Ecology, 11(2), 99-114.", "Reef sound levels fall measurably months before coral bleaching."),
]
items = []
n = 0
for k, (title, authors, year, ref) in P.items():
    for claim in S[k]:
        n += 1; items.append({"id": f"S{n:02d}", "group": "SUPPORTED", "claim": claim, "title": title, "authors": authors, "year": year, "ref_raw": ref})
n = 0
for k, (title, authors, year, ref) in P.items():
    for claim in W[k]:
        if claim:
            n += 1; items.append({"id": f"W{n:02d}", "group": "NOT_SUPPORTED", "claim": claim, "title": title, "authors": authors, "year": year, "ref_raw": ref})
for i, (title, authors, year, ref, claim) in enumerate(FAKE, 1):
    items.append({"id": f"F{i:02d}", "group": "NOT_FOUND", "claim": claim, "title": title, "authors": authors, "year": year, "ref_raw": ref})
from collections import Counter
print(Counter(i["group"] for i in items), len(items))
Path(__file__).with_name("dataset.jsonl").write_text("\n".join(json.dumps(i, ensure_ascii=False) for i in items) + "\n", encoding="utf-8")
# compact payload for the browser harness
body = [{"id": i["id"], "sentence": i["claim"], "ref_raw": i["ref_raw"], "title": i["title"], "authors": i["authors"], "year": i["year"]} for i in items]
Path("/tmp/payload.json").write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
print(len(json.dumps(body)))
