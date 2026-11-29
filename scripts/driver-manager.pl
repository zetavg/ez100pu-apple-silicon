#!/usr/bin/perl
# MIT. Fixed system paths; no privileged shell, downloads, builds, or re-signing.
use strict;
use warnings;
use Digest::SHA qw(sha256_hex);
use Fcntl qw(:DEFAULT :mode O_NOFOLLOW);
use File::Path qw(remove_tree);
use JSON::PP;
use Cwd qw(abs_path);

my @files = ('Contents/Info.plist', 'Contents/MacOS/libccid.dylib',
             'Contents/_CodeSignature/CodeResources');
my @dirs = ('', 'Contents', 'Contents/MacOS', 'Contents/_CodeSignature');
my $legacy = 'ec169991b17f9bace8b99ae0eb5bbabc0668fb2930599394153e7bd86c429441';

sub exists_path { return scalar lstat($_[0]); }
sub read_file {
    my ($path) = @_;
    sysopen(my $fh, $path, O_RDONLY | O_NOFOLLOW) or die "Open $path: $!\n";
    my @st = stat($fh);
    S_ISREG($st[2]) && $st[3] == 1 or die "Not a single-link regular file: $path\n";
    $st[7] <= 16 * 1024 * 1024 or die "File too large: $path\n";
    local $/;
    return <$fh>;
}
sub write_file {
    my ($path, $content, $mode) = @_;
    sysopen(my $fh, $path, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, $mode)
        or die "Create $path: $!\n";
    print {$fh} $content or die "Write $path: $!\n";
    close($fh) or die "Close $path: $!\n";
}
sub secure_dir {
    my ($path, $create, $created, $test) = @_;
    my $current = '';
    for my $part (split '/', $path) {
        next if $part eq '';
        $current .= "/$part";
        if (!exists_path($current)) {
            $create or die "Directory missing: $current\n";
            mkdir($current, 0755) or die "mkdir $current: $!\n";
            push @$created, $current;
        }
        my @st = lstat($current);
        S_ISDIR($st[2]) && !S_ISLNK($st[2]) or die "Unsafe directory: $current\n";
        # Test fixtures are unprivileged. Production has no test/root override.
        if (!$test) {
            $st[4] == 0 && !($st[2] & 0022)
                or die "Requires root-owned, non-group/world-writable directory: $current\n";
            open(my $ls, '-|', '/bin/ls', '-lde', $current) or die "ls: $!\n";
            my $line = <$ls>;
            close($ls) or die "Cannot inspect ACL: $current\n";
            $line !~ /^\S{10}\+/ or die "ACL-bearing directory requires manual review: $current\n";
        }
    }
}
sub bundle_hashes {
    my ($path) = @_;
    my %allowed = map { $_ => 1 } (@files, @dirs);
    my $walk;
    $walk = sub {
        my ($relative) = @_;
        $allowed{$relative} or die "Unexpected bundle entry: $relative\n";
        my $full = length($relative) ? "$path/$relative" : $path;
        my @st = lstat($full);
        @st && !S_ISLNK($st[2]) or die "Missing or symlink bundle entry: $full\n";
        if (S_ISDIR($st[2])) {
            grep($_ eq $relative, @dirs) or die "Unexpected directory: $full\n";
            opendir(my $dh, $full) or die "opendir $full: $!\n";
            my @entries = grep { $_ ne '.' && $_ ne '..' } readdir($dh);
            closedir($dh);
            $walk->(length($relative) ? "$relative/$_" : $_) for @entries;
        } else {
            S_ISREG($st[2]) && $st[3] == 1 or die "Unsafe bundle entry: $full\n";
        }
    };
    $walk->('');
    return { map { $_ => sha256_hex(read_file("$path/$_")) } @files };
}
sub same_hashes {
    my ($a, $b) = @_;
    return JSON::PP->new->canonical->encode($a) eq JSON::PP->new->canonical->encode($b);
}
sub move_path { rename($_[0], $_[1]) or die "rename $_[0] -> $_[1]: $!\n"; }
sub save_record {
    my ($state, $record) = @_;
    unlink("$state/record.new") if exists_path("$state/record.new");
    write_file("$state/record.new", JSON::PP->new->canonical->encode($record), 0600);
    move_path("$state/record.new", "$state/record.json");
}
sub remove_owned_bundle {
    my ($path, $hashes) = @_;
    same_hashes(bundle_hashes($path), $hashes) or die "Bundle changed; preserving $path\n";
    # Delete exactly the verified entries, never arbitrary recursive system paths.
    unlink("$path/$_") or die "unlink: $!\n" for @files;
    rmdir(length($_) ? "$path/$_" : $path) or die "rmdir: $!\n" for reverse @dirs;
}
sub recover {
    my ($state, $drivers, $r) = @_;
    # Each step can be replayed after interruption. Refuse ambiguous replacements.
    my $target = "$drivers/ifd-ez.bundle";
    if ($r->{phase} eq 'restored') {
        # Restoration completed before an interruption during cleanup.
    } elsif ($r->{phase} eq 'installing') {
        if (!exists_path("$state/payload") && exists_path($target)) {
            remove_owned_bundle($target, $r->{hashes});
        }
    } elsif ($r->{phase} eq 'uninstalling') {
        if (exists_path($target) && !exists_path("$state/removed")) {
            same_hashes(bundle_hashes($target), $r->{hashes}) or die "Installed driver changed\n";
            move_path($target, "$state/removed");
        }
    } else { die "Invalid recovery phase\n"; }
    for my $pair (['driver', 'ifd-ez.bundle'], ['vendor', 'ezusb.bundle']) {
        my ($backup, $name) = @$pair;
        next unless exists_path("$state/backup-$backup");
        !exists_path("$drivers/$name") or die "Restore collision: $drivers/$name; backups preserved in $state\n";
        move_path("$state/backup-$backup", "$drivers/$name");
    }
    $r->{phase} = 'restored';
    save_record($state, $r);
    for my $name ('payload', 'removed') {
        remove_owned_bundle("$state/$name", $r->{hashes}) if exists_path("$state/$name");
    }
    unlink("$state/record.json") or die "Remove record: $!\n";
    unlink("$state/record.new") if exists_path("$state/record.new");
    # Only remove empty directories that this transaction created.
    rmdir($_) for reverse @{$r->{created}};
}
sub manage {
    my ($action, $bundle, $disable_vendor, $replace, $base, $test, $expected) = @_;
    my $drivers = "$base/usr/local/libexec/SmartCardServices/drivers";
    my $state = "$base/private/var/db/ez100pu-apple-silicon";
    my @created;
    # Inspect everything before creating anything in the driver search path.
    secure_dir("$base/private/var/db", 0, \@created, $test);
    secure_dir($state, 1, \@created, $test);
    chmod(0700, $state) or die "chmod state: $!\n";
    mkdir("$state/lock", 0700) or die "Another operation or stale lock at $state/lock; inspect before removing it\n";
    my $ok = eval {
        my $record = exists_path("$state/record.json") ? decode_json(read_file("$state/record.json")) : undef;
        if ($record && $record->{phase} ne 'installed') {
            secure_dir($drivers, 0, \@created, $test);
            recover($state, $drivers, $record);
            die "Recovered interrupted operation; re-run the requested command\n";
        }
        if ($action eq 'uninstall') {
            if (!$record) { print "No managed installation; existing drivers left untouched.\n"; }
            else {
            secure_dir($drivers, 0, \@created, $test);
            same_hashes(bundle_hashes("$drivers/ifd-ez.bundle"), $record->{hashes})
                or die "Installed driver changed; files and backups preserved\n";
            # Detect restore collisions before moving the installed driver.
            !exists_path("$state/backup-vendor") || !exists_path("$drivers/ezusb.bundle")
                or die "Vendor restore collision; files and backups preserved\n";
            $record->{phase} = 'uninstalling';
            save_record($state, $record);
            recover($state, $drivers, $record);
            print "Driver removed; previous drivers restored. Reboot before using smart cards.\n";
            }
        } else {
        !$record or die "Already managed; uninstall to restore previous drivers before installing again\n";
        defined($bundle) or die "Use --bundle PATH --sha256 DIGEST (see build-from-source.sh). Legacy prebuilt is disabled.\n";
        # Snapshot first. Never sign a downloaded or changed bundle as root.
        my $hashes = bundle_hashes($bundle);
        ($test || sha256_hex(join('', map { $hashes->{$_} } @files)) eq $expected)
            or die "Bundle SHA-256 mismatch\n";
        $hashes->{$files[1]} ne $legacy or die "Legacy vulnerable prebuilt driver is disabled; build the updated sources\n";
        !exists_path("$state/payload") or die "Unrecorded staging data; inspect $state\n";
        mkdir("$state/payload", 0700) or die "mkdir payload: $!\n";
        for my $dir (@dirs[1..$#dirs]) { mkdir("$state/payload/$dir", 0755) or die "mkdir payload/$dir: $!\n"; }
        for my $file (@files) {
            my $content = read_file("$bundle/$file");
            sha256_hex($content) eq $hashes->{$file} or die "Source changed while copying\n";
            write_file("$state/payload/$file", $content, $file =~ /dylib$/ ? 0755 : 0644);
        }
        chmod(0755, "$state/payload");
        same_hashes(bundle_hashes("$state/payload"), $hashes) or die "Staged snapshot changed\n";
        validate_bundle("$state/payload", $test);
        secure_dir($drivers, 1, \@created, $test);
        (stat($state))[0] == (stat($drivers))[0] or die "State and driver directories must be on the same filesystem\n";
        my $target = "$drivers/ifd-ez.bundle";
        !exists_path($target) || $replace or die "Existing driver: use --replace to back it up, or leave it untouched\n";
        !exists_path("$drivers/ezusb.bundle") || $disable_vendor or die "Vendor driver present: use --disable-vendor to back it up\n";
        # Existing entries may contain arbitrary symlinks: rename the entry itself,
        # never traverse, chown, sign or delete its contents.
        my $r = { phase => 'installing', hashes => $hashes, created => \@created };
        save_record($state, $r);
        move_path($target, "$state/backup-driver") if exists_path($target);
        move_path("$drivers/ezusb.bundle", "$state/backup-vendor") if exists_path("$drivers/ezusb.bundle");
        move_path("$state/payload", $target);
        $r->{phase} = 'installed';
        save_record($state, $r);
        print "Driver installed. Backups: $state\nReboot before using smart cards, then run scripts/verify.sh.\n";
        }
        1;
    };
    my $error = $@;
    if (!$ok && exists_path("$state/record.json")) {
        eval {
            my $r = decode_json(read_file("$state/record.json"));
            recover($state, $drivers, $r) if $r->{phase} eq 'installing';
        };
        $error .= "Recovery needs attention: $@" if $@;
    }
    # A failed preflight can leave only our known staging entries.
    if (!$ok && !exists_path("$state/record.json") && exists_path("$state/payload")) {
        # This staging directory is private, root-owned and created only by us.
        remove_tree("$state/payload");
    }
    rmdir("$state/lock") or die "Cannot release lock: $!\n";
    rmdir($state) unless exists_path("$state/record.json") || exists_path("$state/payload");
    die $error unless $ok;
    return 1;
}
sub validate_bundle {
    my ($path, $test) = @_;
    return if $test;
    system('/usr/bin/plutil', '-lint', "$path/Contents/Info.plist") == 0 or die "Invalid plist\n";
    for my $check (['CFBundleIdentifier', 'fr.apdu.ccid.ezIFD'],
                   ['CFBundleExecutable', 'libccid.dylib'],
                   ['CFBundleShortVersionString', '1.8.4'],
                   ['ifdLogLevel', '0x0003'],
                   ['ifdDriverOptions', '0x0000']) {
        open(my $plist, '-|', '/usr/libexec/PlistBuddy', '-c', "Print :$check->[0]", "$path/Contents/Info.plist") or die "PlistBuddy: $!\n";
        my $value = <$plist> // ''; chomp($value);
        close($plist) && $value eq $check->[1] or die "Unexpected plist value: $check->[0]\n";
    }
    system('/usr/bin/codesign', '--verify', '--strict', '--deep', $path) == 0 or die "Invalid existing signature\n";
    open(my $lipo, '-|', '/usr/bin/lipo', '-archs', "$path/Contents/MacOS/libccid.dylib") or die "lipo: $!\n";
    local $/; my $arch = <$lipo>; close($lipo) or die "lipo failed\n";
    $arch =~ /\barm64\b/ or die "An arm64 driver is required\n";
    open(my $otool, '-|', '/usr/bin/otool', '-L', "$path/Contents/MacOS/libccid.dylib") or die "otool: $!\n";
    my $links = <$otool>; close($otool) or die "otool failed\n";
    my $id_seen = 0;
    for my $line (split /\n/, $links) {
        next unless $line =~ /^\s+(\S+)\s+\(/;
        # otool -L lists this dylib own install name before dependencies.
        next if !$id_seen++ && $1 eq '@rpath/libccid.dylib';
        $1 =~ m{^/(?:usr/lib/|System/Library/)} or die "Non-system runtime dependency: $1\n";
    }
}
sub main {
    umask(0022);
    $^O eq 'darwin' or die "macOS only\n";
    $> == 0 or die "Run with sudo\n";
    my $action = shift @ARGV // '';
    $action =~ /\A(?:install|uninstall)\z/ or die "Invalid action\n";
    my ($bundle, $digest, $vendor, $replace);
    while (@ARGV) {
        my $arg = shift @ARGV;
        if ($action eq 'install' && $arg eq '--bundle') { $bundle = shift @ARGV // die "Missing bundle\n"; }
        elsif ($action eq 'install' && $arg eq '--sha256') { $digest = shift @ARGV // die "Missing digest\n"; }
        elsif ($action eq 'install' && $arg eq '--disable-vendor') { $vendor = 1; }
        elsif ($action eq 'install' && $arg eq '--replace') { $replace = 1; }
        else { die "Unknown argument: $arg\n"; }
    }
    if ($action eq 'install') {
        defined($bundle) && defined($digest) && $digest =~ /\A[0-9a-f]{64}\z/
            or die "Usage: sudo ./scripts/install.sh --bundle PATH --sha256 DIGEST [--replace] [--disable-vendor]\n";
        # Digest covers all three named files in a fixed order, including plist/signature.
        my $hashes = bundle_hashes($bundle);
        sha256_hex(join('', map { $hashes->{$_} } @files)) eq $digest or die "Bundle SHA-256 mismatch\n";
    }
    $SIG{INT} = $SIG{TERM} = sub { die "Interrupted\n"; };
    manage($action, $bundle, $vendor, $replace, '', 0, $digest);
}
main() unless caller;
1;
