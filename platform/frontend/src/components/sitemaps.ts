import type { SiteNode } from './common';
import { ABSTRACT, ofMaterial } from '../edition';

/* Section tree of every module, shown by "View Module Sitemap (Section Tree)" under the banner.
   d = shown in the Detailed Edition only; a = title used in the Abstract Edition. */
interface Def { n?: string; t: string; c?: Def[]; d?: boolean; a?: string }
const n = (num: string, t: string, c?: Def[], o: { d?: boolean; a?: string } = {}): Def => ({ n: num, t, c, ...o });
const D = { d: true };

function edition(nodes: Def[]): SiteNode[] {
  return nodes.filter(x => !(ABSTRACT && x.d)).map(x => ({
    n: x.n, t: ABSTRACT && x.a ? x.a : x.t, c: x.c ? edition(x.c) : undefined,
  }));
}

export const SITEMAP_1: SiteNode[] = edition([n('1', ofMaterial('Data Standardization'), [
  n('1.1', 'Factory Data (required)', [n('1.1.1', 'Factory Data Upload'), n('1.1.2', 'Factory Data Preview'), n('1.1.3', 'Factory Data Cleaning'),
    n('1.1.4', 'Comparison of Raw and Cleaned Factory Data (side by side)')]),
  n('1.2', 'Literature Data (optional)', [n('1.2.1', 'Literature Data Upload'), n('1.2.2', 'Literature Data Preview'), n('1.2.3', 'Literature Data Cleaning'),
    n('1.2.4', 'Comparison of Raw and Cleaned Literature Data (side by side)')]),
  n('1.3', 'Merging and Gap-Filling (MissForest)', [n('1.3.1', 'Merging of Factory and Literature Data'), n('1.3.2', 'Merging and Gap-Filling Results'),
    n('1.3.3', 'Comparison of Raw and Cleaned Combined Data (side by side)'), n('1.3.4', 'Combined Cleaned Dataset')]),
  n('1.4', 'Target Property Selection', [n('1.4.1', 'Selection of the Target Properties')]),
])]);

export const SITEMAP_2: SiteNode[] = edition([n('2', ofMaterial('AI Inverse Design'), [
  n('2.1', 'Model Pair Selection', [n('2.1.1', 'Selection of the Deep Neural Network (DNN) Model Pair')]),
  n('2.2', 'Candidate Recipe Recommendation based on Desired Properties', [n('2.2.1', 'Desired Property Values and Recommendation Settings')]),
  n('2.3', 'Recommended Candidate Recipes', [n('2.3.1', 'Recommendation Summary'), n('2.3.2', 'All Recommended Candidate Recipes (ranked Composition and Process, desired properties entered by the user)'), n('2.3.3', 'Recommended Candidate Recipe (Rank 1)')]),
  n('2.4', 'Composition and Process Plots', [n('2.4.1', 'Composition Plots', undefined, D), n('2.4.2', 'Process Plots', undefined, D),
    n('2.4.3', 'Best Recommended Optimal Composition and Process', undefined, { a: 'Best Recommended Optimal Composition and Process' })],
    { a: 'Best Recommended Optimal Composition and Process' }),
  n('2.5', 'Output Files of the Recommendation', [n('2.5.1', 'Output Files')]),
])]);

export const SITEMAP_3: SiteNode[] = edition([n('3', ofMaterial('Validation Protocol Engine'), [
  { t: 'Overview of All Candidate Recipes' },
  { t: 'Three Validation Protocols of the Material Recipes (Protocol 1, 2 and 3)', c: [{ t: 'Side-by-Side Comparison of the Three Validation Protocols' },
    { t: 'Validation Protocol 1, 2 and 3 (one card each)' }, { t: 'Full Protocol and Test Standards of One Recipe', d: true }] },
  { t: 'Selected Candidate Recipe', c: [{ t: 'Candidate Recipe and Laboratory Settings' }, { t: 'Selected Candidate Recipe: Composition and Process', d: true }] },
  n('3.1', 'Protocols for Selected Property', [n('3.1.1', 'Laboratory Protocol of the Selected Candidate Recipe'), n('3.1.2', 'Protocol Document'), n('3.1.3', 'Supporting Documents (KS, ISO, ASTM)')]),
  n('3.2', 'Test Standards for Selected Property', [n('3.2.1', 'Primary Test Methods — American Foundry Society (AFS)')]),
  n('3.3', 'Expert Feedback Form', [n('3.3.1', 'Sample Information'), n('3.3.2', 'Measured Property Values'), n('3.3.3', 'Testing Notes and Observations'), n('3.3.4', 'Saving of the Feedback Record and Comparison with the Predicted Values')]),
  n('3.4', 'Expert Review & Analysis Form for Selected Property', [n('3.4.1', 'Automatic Check (Software)'), n('3.4.2', 'Expert Decision'), n('3.4.3', 'Laboratory Release')]),
  n('3.5', 'Output Files of the Validation Protocol Engine'),
])]);

export const SITEMAP_4: SiteNode[] = edition([n('4', ofMaterial('Autonomous Experiment'), [
  n('4.1', 'Overview of the Autonomous-Experiment Study', [n('4.1.1', 'Key Numbers of the Study'), n('4.1.2', 'Test-Set Accuracy of the Uncertainty Models'), n('4.1.3', 'Test Coverage of the Calibrated 90 % Prediction Interval'), n('4.1.4', 'Description of Steps 4.2 – 4.5', undefined, D), n('4.1.5', 'Model Versions', undefined, D)]),
  n('4.2', 'Prediction Uncertainty', [n('4.2.1', 'Forward Model Selection'), n('4.2.2', 'Test Formulations with the Calibrated 90 % Prediction Interval'), n('4.2.3', 'Point-Prediction Accuracy of the Ensemble Mean', undefined, D), n('4.2.4', 'Uncertainty Methods Compared', undefined, D), n('4.2.5', 'Test Coverage vs Nominal Coverage (figure)', undefined, D), n('4.2.6', 'Measured vs Predicted Values (figure)', undefined, D), n('4.2.7', 'Prediction Uncertainty vs Absolute Prediction Error (figure)', undefined, D), n('4.2.8', 'Run Summary Report', undefined, D)]),
  n('4.3', 'Next Experiments (Design of Experiments, DOE)', [n('4.3.1', 'Scenario and Requested Properties'), n('4.3.2', 'Summary of the Candidate DOE Recipes'), n('4.3.3', 'All Candidate DOE Recipes'), n('4.3.4', 'Protocol and Standard Mapping Check (Module 3)'), n('4.3.5', 'Composition Plots', undefined, D), n('4.3.6', 'Process Plots', undefined, D), n('4.3.7', 'Predicted Properties Plots', undefined, D), n('4.3.8', 'Laboratory Feedback Template', undefined, D), n('4.3.9', 'Run Summary Report', undefined, D)]),
  n('4.4', 'Simulated Closed Loop', [n('4.4.1', 'Learning Curves of the Selection Strategies'), n('4.4.2', 'Summary of the Selection Strategies'), n('4.4.3', 'Learning Curves — Request of the AI Inverse Design Module (figure)', undefined, D), n('4.4.4', 'Learning Curves — Rare Request (figure)', undefined, D), n('4.4.5', 'Run Summary Report', undefined, D)]),
  n('4.5', 'Feedback-Driven Retraining (Dry Run)', [n('4.5.1', 'Summary of the Retraining'), n('4.5.2', 'Prediction Audit'), n('4.5.3', 'Synthetic Feedback File', undefined, D), n('4.5.4', 'Run Summary Report', undefined, D)]),
])]);

export const SITEMAP_5: SiteNode[] = edition([n('5', ofMaterial('Project Dashboard'), [
  n('5.1', 'Summary of the Analysis', [n('5.1.1', 'Key Numbers of the Analysis'), n('5.1.2', 'All Recommended Candidate Recipes'), n('5.1.3', 'Recommended Candidate Recipe')]),
  n('5.2', 'Dataset Properties and Process Window', [n('5.2.1', 'Property Ranges by Source', undefined, D), n('5.2.2', 'Relationships between the Target Properties'), n('5.2.3', 'Key Drivers of Each Property', undefined, D), n('5.2.4', 'Factory Process Window', undefined, D), n('5.2.5', 'Source Profiles of the Training Data', undefined, D)],
    { a: 'Dataset Properties' }),
  n('5.3', 'Forward Model Accuracy', [n('5.3.1', 'Coefficient of Determination (R²) on the Test Set')]),
  n('5.4', 'Validation Protocol Engine and Autonomous Experiment Results', [n('5.4.1', 'Validation Protocol Engine Status'), n('5.4.2', 'Autonomous Experiment — Key Results')]),
  n('5.5', 'Output Files', [n('5.5.1', 'Output Files of All Modules')]),
])]);
