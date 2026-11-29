# Definitions

This file defines shared terms for Nexus AlphaHunter.

## Candidate Stock

A candidate stock is a public company that has been identified by AlphaHunter as potentially worth research based on at least one evidence-backed signal from an approved source.

A candidate stock is not a recommendation to buy, sell, hold, or trade.

## Watchlist Stock

A watchlist stock is a candidate stock that has enough supporting evidence to justify continued monitoring.

Watchlist status means the company should receive ongoing research attention. It does not imply expected return, portfolio fit, or trading action.

## High-Conviction Research Candidate

A high-conviction research candidate is a watchlist stock with a complete evidence package, documented confidence score rationale, reviewed red flags, required backtest support where applicable, and human approval.

This label indicates research priority only. It is not an investment recommendation or return forecast.

## Red Flag

A red flag is a material risk indicator that may weaken, pause, reject, or require review of a candidate.

Red flags include business, market, compliance, evidence, data-quality, and model-risk concerns. Red flags must be tied to source evidence or documented reviewer observations.

## Evidence Package

An evidence package is the structured collection of sources, extracted signals, claims, red flags, confidence inputs, backtest references, reviewer notes, and audit references used to support a candidate's status.

An evidence package must make it possible to understand why the company was surfaced and what uncertainty remains.

## Confidence Score

A confidence score is a documented assessment of evidence strength and research quality.

It may consider source reliability, freshness, independent confirmation, signal consistency, red flags, data completeness, and backtest support. It must not be presented as a probability of return, expected return, or price target.

## Human Approval Gate

A human approval gate is a required checkpoint where an authorized reviewer must approve, reject, request changes, or escalate before the system can perform a high-impact action.

Examples include high-conviction promotion, external publication, ranking release, red flag override, and confidence methodology change.

## Backtest Requirement

A backtest requirement is the obligation to test a systematic signal against historical data before using that signal to support high-conviction status or broad comparative rankings.

Backtests must document methodology, data sources, time period, bias controls, metrics, limitations, and reproducibility. Backtests do not guarantee future results.

## Alert Condition

An alert condition is a predefined research trigger that notifies users when a monitored event occurs.

Examples include a new filing, material news event, red flag, confidence score change, watchlist transition, source correction, or thesis-impacting data update. Alerts are research prompts, not trading instructions.

## Supporting Nexus Terms

## Agent Operating Standard

The `agent-operating-standard` requires each agent to have a defined role, permitted actions, prohibited actions, inputs, outputs, failure modes, and audit behavior.

## Evidence Standard

The `evidence-standard` requires material claims, signals, scores, rankings, and state transitions to be traceable to source evidence.

## Contract Usage Standard

The `contract-usage-standard` requires versioned schemas for service calls, agent handoffs, data objects, and state transition records.

## State Machine Standard

The `state-machine-standard` requires explicit lifecycle states, allowed transitions, transition guards, and auditable transition events.

## Model Routing Standard

The `model-routing-standard` requires model selection to be based on task risk, complexity, citation requirements, review requirements, cost, and latency.

## Audit Trail Standard

The `audit-trail-standard` requires material system actions, model outputs, evidence changes, approvals, overrides, and external publications to be recorded.

