# Reconstructing hand and foot contacts from an onboard camera

`g1_contact_recovery` · v1.0.1 · Reconstruction · Automatic grading

When does a humanoid first touch its surroundings with a hand or foot? Three climbing attempts include loss of balance and recovery. Each case pairs a silent six-second, 50 fps video with a still image of the terrain. The only moving camera is mounted on the robot’s torso.

## Blind trial

Export one case per fresh session. Supply exactly `prompt.txt`, `onboard.mp4` and `terrain.png`. Allow local frame inspection and offline programming. Withhold other trials, external resources, the reference files, this guide and the model answers. Use equal resources and collect one final response.

Return a chronological JSON array. An item such as `{"frame":42,"part":"LH"}` denotes the first contact of a left hand at frame 42. The four labels are LH and RH for hands, LF and RF for feet. Left and right refer to the robot. Frame indices start at zero and end at 299. Use `[]` for no new contacts.

Track rung edges to estimate camera movement. Check when a hand or foot stops relative to the terrain, reverses direction or moves with a surface. Changes in viewpoint can provide indirect evidence when a part leaves the frame. Keep sliding contact as a single event.

## Reference and uncertainty

The 500 Hz simulation ledger records geometric contacts with the floor, deck, rails and rungs. Count any signed distance ≤ 0 between a scored shape and a surface. Include light grazes. The hand spheres exclude the wrists. Foot shapes exclude the legs. Ignore self-contact.

For each part, merge contacts separated by fewer than 40 clear samples (80 ms). Exactly 40 clear samples allow a new event. Exclude contacts already in progress at frame 0. Round the onset up to frame `ceil(tick / 10)` after merging. Different parts may touch simultaneously.

Of 65 events, 10 have no touching sample on the video clock. For 42 events, the relevant mesh has no visible pixel in the nine-frame window centered on the onset. These groups overlap. Indirect clues can support a hypothesis even when the images leave timing ambiguous. Each case includes the underlying collision pairs and a binary contact table for independent verification.

## Grading

Match within each part at two inclusive tolerances, ±2 frames and ±4 frames. In each window, maximize the number of one-to-one pairs, breaking ties by minimum total absolute frame error. Sum hits across parts. For each window, `F1 = 2 × hits / (predictions + reference events)`. Duplicate predictions count in the denominator. The case score is `50 × (F1_2 + F1_4)`. The task score averages all three cases equally before rounding.

Use Python 3.10+ with its standard library. Video playback requires H.264 support. From the extracted task root, run the commands below.

```sh
python3 -B grading/g1_contact_recovery/export_case.py A ../trial-A
python3 -B grading/g1_contact_recovery/evidence.py
python3 -B grading/g1_contact_recovery/score.py examples
python3 -B grading/g1_contact_recovery/score.py one g1_contact_recovery/A reply.json
python3 -B grading/g1_contact_recovery/score.py batch entries.jsonl --details
python3 -B grading/g1_contact_recovery/score.py pilots
python3 -B grading/g1_contact_recovery/agent_trials.py
```

Use a raw array in `reply.json`. Each batch line has an `id` and `answer.events`. Reviewed `invalid`, `empty`, `timeout` or `abstention` status records score zero. Missing cases leave the task score undefined. Worked examples cover exact (100), triplicated (50) and empty (0) answers in each case.

## Agent trial

On 28 December 2026 we used Codex to test both models at Ultra effort on A, B and C. All 12 sessions returned an answer. We scored one response per session. The first session launched for each model and case counts toward the pilot mean, regardless of which session finished first.

| Model | Run | A | B | C | Mean / 100 |
| --- | --- | ---: | ---: | ---: | ---: |
| GPT-6.3 Astra Ultra | First | 41.46 | 41.67 | 52.94 | 45.36 |
| GPT-6.2 Astra Ultra | First | 23.68 | 34.21 | 32.26 | 30.05 |
| GPT-6.3 Astra Ultra | Repeat | 45.45 | 42.50 | 44.12 | 44.02 |
| GPT-6.2 Astra Ultra | Repeat | 16.67 | 47.06 | 31.58 | 31.77 |

An empty prediction scores 0. Reporting all four parts every seven frames scores 19.23 on average over the seven possible starting offsets. Neither baseline uses the images.

Each run used a fresh Codex session and a different folder on a shared machine. We supplied only the English prompt, `onboard.mp4` and `terrain.png`. The models could inspect frames and run local code. We prohibited outside evidence, network access, contact with other agents and calls to external models by instruction. The sessions had no separate OS sandbox. We checked the recorded tool calls and found no evidence of prohibited access. The target of 15–20 calls was advisory. No fixed time limit applied.

During the first GPT-6.2 run on C we asked whether a technical problem was blocking progress. We provided no hints, new evidence or scores.

The complete ZIP contains the exact prompts and raw replies for each case. Use `score.py pilots` for the first run or `agent_trials.py` for both runs and the baselines. The latter also checks that the trial prompts match the solver inputs and that the saved answers agree with the final replies.

Archive paths follow `ground_truth/g1_contact_recovery/<case>/agent_trial.md`. Each record links to the original JSON files in the same folder.

## Source and permission

LUO Junshi supplied ACP-based Unitree G1 simulations recorded in MuJoCo 3.16.0. The clips use three distinct start groups and two ladder layouts. They replay saved poses with a simulated G1 Rev 1.0 camera mount and nominal D435 RGB optics. The 50 fps sample rate follows the saved motions.

LUO Junshi authorizes public release, reuse and redistribution of all submitted materials for PoirotBench. Retain the contributor credit.
