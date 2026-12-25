# Supply chain and cloud

Open this when the scope has CI workflows, build or release scripts, package files, containers, or files that set up servers and cloud services.

## CI workflows

- Can code from an outside pull request run with secrets or a token that can write? Look for `pull_request_target` and `workflow_run` that check out the pull request's code.
- Does a title, branch name or comment end up inside a script line, such as `${{ github.event.pull_request.title }}`?
- Does each job have only the token rights it needs?
- Can an outside pull request fill a cache or an artifact that a trusted job uses later?
- Do self-hosted runners take jobs from outsiders, or keep files between jobs?

## What the build uses

- Are actions, base images and downloaded tools fixed to a commit or digest, and are downloads checked?
- Is there a lock file, and does the build use it?
- Can a private package name be taken on a public registry?
- Do install hooks or generated files run code that nobody reviewed?

## Releases

- Who can publish, and is a review needed between a merge and a release?
- Is the thing that is released the thing that was tested, and can users check where it came from?
- If the program updates itself, does it check a signature, and refuse an older version?

## Cloud and servers

- Do roles name what they need, or use `*`? Follow what an application's role could do if the application were taken over.
- Can a cloud role be used by any repository or branch? Check the subject in its trust rule.
- Are databases, dashboards, storage buckets or debug ports open to the internet?
- Do containers run as root, privileged, with the host's files, or with the Docker socket?
- Are secrets in images, build arguments, state files or plain settings?
- Do test and production share accounts, keys or data?
- Does the deployed setting switch on debug mode, or switch off a check that the code relies on?

## Not a finding

- An unpinned action or image alone, when it gets no secret and cannot change what is released. List it as advice, if the person wants advice.
- A known vulnerable package. The scanners report those; use `security-verification`.
- Example or test files that are never deployed. Check that they are not.
- A setting that you cannot see from here, such as branch protection. Ask it as a question.
