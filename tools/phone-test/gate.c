#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <linux/audit.h>
#include <linux/capability.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <sched.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

#define COUNT(a) (sizeof(a) / sizeof((a)[0]))

static const int denied[] = {
    SYS_mount, SYS_umount2, SYS_pivot_root, SYS_chroot, SYS_unshare, SYS_setns,
    SYS_move_mount, SYS_open_tree, SYS_fsopen, SYS_fsconfig, SYS_fsmount, SYS_fspick,
    SYS_mount_setattr, SYS_keyctl, SYS_add_key, SYS_request_key, SYS_bpf,
    SYS_perf_event_open, SYS_userfaultfd, SYS_io_uring_setup, SYS_io_uring_enter,
    SYS_io_uring_register, SYS_kexec_load, SYS_kexec_file_load, SYS_init_module,
    SYS_finit_module, SYS_delete_module, SYS_reboot, SYS_swapon, SYS_swapoff, SYS_acct,
    SYS_quotactl, SYS_open_by_handle_at, SYS_name_to_handle_at, SYS_ptrace,
    SYS_process_vm_readv, SYS_process_vm_writev, SYS_pidfd_getfd, SYS_syslog, SYS_vmsplice,
};

static void die(const char *what) {
    perror(what);
    exit(1);
}

static void filter(void) {
    struct sock_filter f[256];
    int n = 0;
#define ADD(x) f[n++] = (struct sock_filter)x
#define LOAD(off) ADD(BPF_STMT(BPF_LD | BPF_W | BPF_ABS, off))
#define RET(v) ADD(BPF_STMT(BPF_RET | BPF_K, v))
#define EQ(v, yes, no) ADD(BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, v, yes, no))
    LOAD(offsetof(struct seccomp_data, arch));
    EQ(AUDIT_ARCH_X86_64, 1, 0);
    RET(SECCOMP_RET_KILL_PROCESS);
    LOAD(offsetof(struct seccomp_data, nr));
    ADD(BPF_JUMP(BPF_JMP | BPF_JGE | BPF_K, 0x40000000, 0, 1));
    RET(SECCOMP_RET_ERRNO | ENOSYS);
    for (size_t i = 0; i < COUNT(denied); i++) {
        EQ(denied[i], 0, 1);
        RET(SECCOMP_RET_ERRNO | EPERM);
    }
    EQ(SYS_clone3, 0, 1);
    RET(SECCOMP_RET_ERRNO | ENOSYS);
    EQ(SYS_clone, 0, 4);
    LOAD(offsetof(struct seccomp_data, args[0]));
    ADD(BPF_JUMP(BPF_JMP | BPF_JSET | BPF_K,
                 CLONE_NEWNS | CLONE_NEWUSER | CLONE_NEWNET | CLONE_NEWPID | CLONE_NEWIPC |
                     CLONE_NEWUTS | CLONE_NEWCGROUP,
                 0, 1));
    RET(SECCOMP_RET_ERRNO | EPERM);
    RET(SECCOMP_RET_ALLOW);
    /* sockets: unix, ip and route netlink only, which keeps vsock, alg and packet out */
    EQ(SYS_socket, 0, 9);
    LOAD(offsetof(struct seccomp_data, args[0]));
    EQ(AF_UNIX, 6, 0);
    EQ(AF_INET, 5, 0);
    EQ(AF_INET6, 4, 0);
    EQ(AF_NETLINK, 0, 2);
    LOAD(offsetof(struct seccomp_data, args[2]));
    EQ(0, 1, 0);
    RET(SECCOMP_RET_ERRNO | EAFNOSUPPORT);
    RET(SECCOMP_RET_ALLOW);
    RET(SECCOMP_RET_ALLOW);

    struct sock_fprog prog = {.len = n, .filter = f};
    if (prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &prog)) die("seccomp");
}

static void limit(int what, rlim_t value) {
    struct rlimit r = {value, value};
    if (setrlimit(what, &r)) die("rlimit");
}

static void drop(void) {
    if (sethostname("sandbox", 7)) die("hostname");
    limit(RLIMIT_CORE, 0);
    limit(RLIMIT_NOFILE, 1024);
    limit(RLIMIT_FSIZE, 128u << 20);
    for (int cap = 0; cap <= CAP_LAST_CAP; cap++)
        if (prctl(PR_CAPBSET_DROP, cap, 0, 0, 0) && errno != EINVAL) die("capbset");
    if (setgroups(0, NULL)) die("setgroups");
    if (setresgid(1000, 1000, 1000)) die("setgid");
    if (setresuid(1000, 1000, 1000)) die("setuid");
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)) die("no_new_privs");
    filter();
}

static int receive(int control) {
    char byte, space[CMSG_SPACE(sizeof(int))];
    struct iovec iov = {&byte, 1};
    struct msghdr msg = {.msg_iov = &iov, .msg_iovlen = 1,
                         .msg_control = space, .msg_controllen = sizeof space};
    ssize_t got = recvmsg(control, &msg, MSG_CMSG_CLOEXEC);
    if (got < 0 && errno == EINTR) return -2;
    if (got <= 0) return -1;
    struct cmsghdr *c = CMSG_FIRSTHDR(&msg);
    if (!c || c->cmsg_type != SCM_RIGHTS) return -2;
    int fd;
    memcpy(&fd, CMSG_DATA(c), sizeof fd);
    return fd;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    int control = atoi(argv[1]);
    if (fcntl(control, F_SETFD, FD_CLOEXEC)) die("control");
    if (control > 3) close_range(3, control - 1, 0);
    close_range(control + 1, ~0u, 0);
    drop();
    if (chdir("/home/guest")) die("home");

    pid_t init = fork();
    if (init == 0) {
        execl("/bin/bash", "bash", "/opt/kit/init.sh", (char *)NULL);
        die("init");
    }
    int status;
    if (waitpid(init, &status, 0) != init || status) {
        fprintf(stderr, "init failed\n");
        return 1;
    }
    if (write(control, "r", 1) != 1) die("ready");
    signal(SIGCHLD, SIG_IGN);

    for (;;) {
        int fd = receive(control);
        if (fd == -1) return 0;
        if (fd < 0) continue;
        if (fork() == 0) {
            signal(SIGCHLD, SIG_DFL);
            setsid();
            dup2(fd, 0);
            dup2(fd, 1);
            if (fd > 1) close(fd);
            execl("/usr/bin/sshd", "/usr/bin/sshd", "-i", "-e", "-f", "/etc/ssh/sshd_config",
                  (char *)NULL);
            die("sshd");
        }
        close(fd);
    }
}
