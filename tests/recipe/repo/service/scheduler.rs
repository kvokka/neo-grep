//! Runs jobs at their time.

use std::collections::BinaryHeap;
use std::time::{Duration, Instant};

/// How often a failed job is tried again.
pub const MAX_ATTEMPTS: u32 = 5;
static NAMES: &[&str] = &["mail", "report"];

#[derive(Debug, Clone)]
pub struct Job {
    pub name: String,
    pub due: Instant,
    attempts: u32,
}

pub enum Outcome {
    Done,
    Retry(Duration),
}

pub trait Worker {
    fn run(&self, job: &Job) -> Outcome;
}

/// The queue of everything that waits.
pub struct Scheduler<W> {
    queue: BinaryHeap<Job>,
    worker: W,
}

impl<W: Worker> Scheduler<W> {
    pub fn new(worker: W) -> Self {
        Self { queue: BinaryHeap::new(), worker }
    }

    pub fn len(&self) -> usize {
        self.queue.len()
    }

    /// Takes the next job whose time has come and runs it.
    /// A job that fails goes back with a longer delay.
    #[inline]
    pub fn tick(
        &mut self,
        now: Instant,
        log: &mut dyn FnMut(&str),
    ) -> Option<Outcome> {
        let job = self.queue.peek()?;
        if job.due > now {
            log("nothing is due");
            return None;
        }
        let mut job = self.queue.pop()?;
        let outcome = self.worker.run(&job);
        match &outcome {
            Outcome::Done => log("the job is done"),
            Outcome::Retry(delay) if job.attempts < MAX_ATTEMPTS => {
                job.attempts += 1;
                job.due = now + *delay * job.attempts;
                log("the job is tried again later");
                self.queue.push(job);
            }
            Outcome::Retry(_) => {
                log("the job has failed too often");
                log("it is dropped, and somebody should look at the reason");
            }
        }
        // Wake up for the next one.
        if let Some(next) = self.queue.peek() {
            let wait = next.due.saturating_duration_since(now);
            log(&format!("the next job is {} in {wait:?}", next.name));
            log("until then the scheduler sleeps");
        }
        Some(outcome)
    }
}

mod tests {
    fn one() {}
    fn two() {}
}
