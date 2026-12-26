/* Petit lanceur ELF de l'AppImage : il satisfait l'exigence d'appimagetool
 * (un binaire ELF dans AppDir) et lance le vrai lanceur Python de l'app.
 * Compilé dans la CI avec gcc ; jamais utilisé hors AppImage. */
#include <stdio.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv) {
    char exe[4096];
    ssize_t n = readlink("/proc/self/exe", exe, sizeof(exe) - 1);
    if (n < 0) {
        perror("readlink");
        return 1;
    }
    exe[n] = '\0';
    /* exe = <AppDir>/usr/bin/ps5-download-manager-launcher → retirer /ps5-download-manager-launcher, /bin, /usr */
    for (int i = 0; i < 3; i++) {
        char *slash = strrchr(exe, '/');
        if (!slash) return 1;
        *slash = '\0';
    }
    char target[4352];
    snprintf(target, sizeof(target), "%s/usr/share/ps5-download-manager/ps5-download-manager", exe);
    argv[0] = target;
    execv(target, argv);
    perror("execv");
    return 1;
}
