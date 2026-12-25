// Orbit.app: starts Orbit in the background (no Terminal window). Which folder it starts is in
// Contents/Resources/folder, written by make_app.py, so the same program works on every Mac.
// It stays the parent process, so macOS asks for, and remembers, permissions for this app.
#include <mach-o/dyld.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/wait.h>
#include <sys/stat.h>
#include <time.h>

extern char **environ;
static pid_t child = 0;
static void forward(int sig) { (void)sig; if (child > 0) kill(child, SIGINT); }

// Without a Terminal nobody would see why it did not start.
static void tell(const char *log) {
    char text[1600];
    snprintf(text, sizeof text, "display alert \"Orbit could not start\" message \"The reason is in %s. Setting Orbit up again often helps; nothing is lost.\"", log);
    char *argv[] = {"/usr/bin/osascript", "-e", text, NULL};
    pid_t p;
    if (posix_spawn(&p, argv[0], NULL, NULL, argv, environ) == 0) waitpid(p, NULL, 0);
}

int main(void) {
    const char *home = getenv("HOME");
    if (!home) return 1;
    char dir[1024] = "", py[1100], logdir[1100], log[1200];
    char me[2048], where[2200];          // .../Orbit.app/Contents/MacOS/Orbit: the app itself is three steps up
    uint32_t room = sizeof me;
    if (_NSGetExecutablePath(me, &room) != 0) return 1;
    for (int i = 0; i < 3; i++) { char *cut = strrchr(me, '/'); if (cut) *cut = 0; }
    setenv("ORBIT_APP", me, 1);
    snprintf(where, sizeof where, "%s/Contents/Resources/folder", me);
    FILE *f = fopen(where, "r");
    if (f) { size_t n = fread(dir, 1, sizeof dir - 1, f); dir[n] = 0; fclose(f); }
    snprintf(py, sizeof py, "%s/.venv/bin/python", dir);
    snprintf(logdir, sizeof logdir, "%s/.orbit", home);
    snprintf(log, sizeof log, "%s/agent.log", logdir);
    mkdir(logdir, 0700);
    chmod(logdir, 0700);
    if (!dir[0] || chdir(dir) != 0) { tell(log); return 1; }
    // Apps opened from Finder get a bare PATH; Claude Code and Homebrew live elsewhere.
    char path[4096];
    snprintf(path, sizeof path, "%s/.local/bin:%s/.npm-global/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:%s/.venv/bin", home, home, dir);     // the last one: its own ffmpeg
    setenv("PATH", path, 1);
    setenv("PYTHONUNBUFFERED", "1", 1);
    setenv("PYTHONNOUSERSITE", "1", 1);  // only what setup put there, nothing from another Python on this Mac
    unsetenv("PYTHONPATH");
    unsetenv("PYTHONHOME");
    time_t began = time(NULL);
    posix_spawn_file_actions_t fa;
    posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_addopen(&fa, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_addopen(&fa, 1, log, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    posix_spawn_file_actions_adddup2(&fa, 1, 2);
    char *argv[] = {py, "main.py", "--handsfree", "--no-wake-word", NULL};
    if (posix_spawn(&child, py, &fa, NULL, argv, environ) != 0) { tell(log); return 1; }
    signal(SIGTERM, forward);
    signal(SIGINT, forward);
    int status = 0;
    while (waitpid(child, &status, 0) < 0) {}
    int code = WIFEXITED(status) ? WEXITSTATUS(status) : 1;
    if (code != 0 && WIFEXITED(status) && time(NULL) - began < 15) tell(log);
    return code;
}
