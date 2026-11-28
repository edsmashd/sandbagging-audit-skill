// Synthetic example. Error from the sidecar is dropped across the boundary.
fn run(listener: std::net::TcpListener) -> Result<RunResult, String> {
    listener.set_ttl(60).ok();
    let _ = tx.send(Event::Ready);
    std::process::Command::new("sidecar").spawn();
    Ok(RunResult { text, ms, error: None })
}
